<?php

declare(strict_types=1);

namespace App\Entity\Repository;

use App\Entity\Interfaces\SongInterface;
use App\Entity\SongHistory;
use App\Entity\Station;
use App\Entity\StationMedia;
use App\Entity\StationPlaylist;
use App\Utilities\Time;
use Carbon\CarbonImmutable;
use DateTimeImmutable;
use RuntimeException;

/**
 * @extends AbstractStationBasedRepository<SongHistory>
 */
final class SongHistoryRepository extends AbstractStationBasedRepository
{
    protected string $entityClass = SongHistory::class;

    public function __construct(
        private readonly ListenerRepository $listenerRepository,
        private readonly StationQueueRepository $stationQueueRepository
    ) {
    }

    /**
     * @param Station $station
     *
     * @return SongHistory[]
     */
    public function getVisibleHistory(
        Station $station,
        ?int $numEntries = null
    ): array {
        $numEntries ??= $station->api_history_items;
        if (0 === $numEntries) {
            return [];
        }

        return $this->em->createQuery(
            <<<'DQL'
                SELECT sh FROM App\Entity\SongHistory sh
                LEFT JOIN sh.media sm
                WHERE sh.station = :station
                AND sh.is_visible = 1
                ORDER BY sh.id DESC
            DQL
        )->setParameter('station', $station)
            ->setMaxResults($numEntries)
            ->execute();
    }


    /**
     * Return distinct music media ordered by completed plays in the trailing period.
     *
     * Commercial, announcement, jingle, and Top Hits playlist history is excluded
     * so the weekly chart is based on songs played as music.
     *
     * @return StationMedia[]
     */
    public function getMostPlayedMedia(
        Station $station,
        DateTimeImmutable $start,
        int $limit = 10
    ): array {
        $rows = $this->em->createQuery(
            <<<'DQL'
                SELECT sm.id AS media_id, COUNT(sh.id) AS play_count,
                    MAX(sh.timestamp_end) AS last_played
                FROM App\Entity\SongHistory sh
                JOIN sh.media sm
                JOIN sh.playlist p
                WHERE sh.station = :station
                AND sh.timestamp_end IS NOT NULL
                AND sh.timestamp_end >= :start
                AND sh.is_visible = 1
                AND p.is_jingle = 0
                AND LOWER(p.name) NOT LIKE :commercial
                AND LOWER(p.name) NOT LIKE :announcement
                AND LOWER(p.name) NOT LIKE :notice
                AND LOWER(p.name) NOT LIKE :jingle
                AND LOWER(p.name) NOT LIKE :bridge
                AND LOWER(p.name) NOT LIKE :institutional
                AND LOWER(p.name) NOT LIKE :spot
                AND LOWER(p.name) NOT LIKE :vht
                AND LOWER(p.name) NOT LIKE :opening
                AND LOWER(p.name) NOT LIKE :breakPlaylist
                AND LOWER(p.name) NOT LIKE :returnPlaylist
                AND LOWER(p.name) NOT LIKE :topHits
                GROUP BY sm.id
                ORDER BY play_count DESC, last_played DESC, media_id ASC
            DQL
        )->setParameter('station', $station)
            ->setParameter('start', $start)
            ->setParameter('commercial', '%comercial%')
            ->setParameter('announcement', '%anuncio%')
            ->setParameter('notice', '%aviso%')
            ->setParameter('jingle', '%vinheta%')
            ->setParameter('bridge', '%ponte%')
            ->setParameter('institutional', '%institucional%')
            ->setParameter('spot', '%spot%')
            ->setParameter('vht', '%vht%')
            ->setParameter('opening', '%abertura%')
            ->setParameter('breakPlaylist', '%break%')
            ->setParameter('returnPlaylist', '%retorno%')
            ->setParameter('topHits', '%top hits%')
            ->setMaxResults(max(1, $limit))
            ->getArrayResult();

        $media = [];
        foreach ($rows as $row) {
            $record = $this->em->find(StationMedia::class, (int)$row['media_id']);
            if ($record instanceof StationMedia) {
                $media[] = $record;
            }
        }

        return $media;
    }


    /**
     * Return media belonging to a program playlist, ranked by listener counts during
     * the actual local-time windows in which that program airs.
     *
     * SongHistory may not contain a playlist relation for tracks played by a custom
     * Liquidsoap source, so membership is resolved through StationPlaylistMedia and
     * the play timestamp is constrained to the supplied program windows.
     *
     * @param array<array{start: DateTimeImmutable, end: DateTimeImmutable}> $playWindows
     * @param int[] $excludeMediaIds Media IDs already used by the weekly chart or another highlight.
     * @return StationMedia[]
     */
    public function getMostListenedMediaInPlaylist(
        Station $station,
        StationPlaylist $playlist,
        array $playWindows,
        array $excludeMediaIds = [],
        int $minimumAudiencePlays = 3,
        int $limit = 10
    ): array {
        if ($playWindows === []) {
            return [];
        }

        $windowConditions = $this->buildPlayWindowConditions($playWindows);
        $excludeClause = ($excludeMediaIds !== [])
            ? 'AND sm.id NOT IN (:excludedMediaIds)'
            : '';

        $query = $this->em->createQuery(sprintf(
            <<<'DQL'
                SELECT sm.id AS media_id,
                    AVG(
                        (
                            COALESCE(sh.listeners_start, sh.listeners_end)
                            + COALESCE(sh.listeners_end, sh.listeners_start)
                        ) / 2
                    ) AS average_listeners,
                    COUNT(sh.id) AS play_count,
                    MAX(sh.timestamp_end) AS last_played
                FROM App\\Entity\\SongHistory sh
                JOIN sh.media sm
                WHERE sh.station = :station
                AND sh.timestamp_end IS NOT NULL
                AND sh.is_visible = 1
                AND (COALESCE(sh.listeners_start, 0) > 0 OR COALESCE(sh.listeners_end, 0) > 0)
                AND EXISTS (
                    SELECT spm.id
                    FROM App\\Entity\\StationPlaylistMedia spm
                    WHERE spm.media = sm
                    AND spm.playlist = :playlist
                )
                AND %s
                %s
                GROUP BY sm.id
                HAVING COUNT(sh.id) >= :minimumAudiencePlays
                ORDER BY average_listeners DESC, play_count DESC, last_played DESC, media_id ASC
            DQL,
            $windowConditions['clause'],
            $excludeClause
        ))->setParameter('station', $station)
            ->setParameter('playlist', $playlist)
            ->setParameter('minimumAudiencePlays', max(1, $minimumAudiencePlays));

        foreach ($windowConditions['parameters'] as $name => $value) {
            $query->setParameter($name, $value);
        }

        if ($excludeMediaIds !== []) {
            $query->setParameter('excludedMediaIds', $excludeMediaIds);
        }

        return $this->hydrateMediaRows(
            $query->setMaxResults(max(1, $limit))->getArrayResult()
        );
    }

    /**
     * Fallback ranking by play count within the program's actual local-time windows.
     *
     * @param array<array{start: DateTimeImmutable, end: DateTimeImmutable}> $playWindows
     * @param int[] $excludeMediaIds Media IDs already used by the weekly chart or another highlight.
     * @return StationMedia[]
     */
    public function getMostPlayedMediaInPlaylist(
        Station $station,
        StationPlaylist $playlist,
        array $playWindows,
        array $excludeMediaIds = [],
        int $limit = 10
    ): array {
        if ($playWindows === []) {
            return [];
        }

        $windowConditions = $this->buildPlayWindowConditions($playWindows);
        $excludeClause = ($excludeMediaIds !== [])
            ? 'AND sm.id NOT IN (:excludedMediaIds)'
            : '';

        $query = $this->em->createQuery(sprintf(
            <<<'DQL'
                SELECT sm.id AS media_id, COUNT(sh.id) AS play_count,
                    MAX(sh.timestamp_end) AS last_played
                FROM App\\Entity\\SongHistory sh
                JOIN sh.media sm
                WHERE sh.station = :station
                AND sh.timestamp_end IS NOT NULL
                AND sh.is_visible = 1
                AND EXISTS (
                    SELECT spm.id
                    FROM App\\Entity\\StationPlaylistMedia spm
                    WHERE spm.media = sm
                    AND spm.playlist = :playlist
                )
                AND %s
                %s
                GROUP BY sm.id
                ORDER BY play_count DESC, last_played DESC, media_id ASC
            DQL,
            $windowConditions['clause'],
            $excludeClause
        ))->setParameter('station', $station)
            ->setParameter('playlist', $playlist);

        foreach ($windowConditions['parameters'] as $name => $value) {
            $query->setParameter($name, $value);
        }

        if ($excludeMediaIds !== []) {
            $query->setParameter('excludedMediaIds', $excludeMediaIds);
        }

        return $this->hydrateMediaRows(
            $query->setMaxResults(max(1, $limit))->getArrayResult()
        );
    }

    /**
     * @param array<array{start: DateTimeImmutable, end: DateTimeImmutable}> $playWindows
     * @return array{clause: string, parameters: array<string, DateTimeImmutable>}
     */
    private function buildPlayWindowConditions(array $playWindows): array
    {
        $conditions = [];
        $parameters = [];

        foreach ($playWindows as $index => $window) {
            $startName = 'playWindowStart' . $index;
            $endName = 'playWindowEnd' . $index;

            $conditions[] = sprintf(
                '(sh.timestamp_start >= :%s AND sh.timestamp_start < :%s)',
                $startName,
                $endName
            );
            $parameters[$startName] = $window['start'];
            $parameters[$endName] = $window['end'];
        }

        return [
            'clause' => '(' . implode(' OR ', $conditions) . ')',
            'parameters' => $parameters,
        ];
    }

    /**
     * @param array<array{media_id: int|string}> $rows
     * @return StationMedia[]
     */
    private function hydrateMediaRows(array $rows): array
    {
        $media = [];
        foreach ($rows as $row) {
            $record = $this->em->find(StationMedia::class, (int)$row['media_id']);
            if ($record instanceof StationMedia) {
                $media[] = $record;
            }
        }

        return $media;
    }

    public function updateSongFromNowPlaying(
        Station $station,
        SongInterface $song
    ): void {
        if (!$this->isDifferentFromCurrentSong($station, $song)) {
            return;
        }

        // Handle track transition.
        $upcomingTrack = $this->stationQueueRepository->findRecentlyCuedSong($station, $song);
        if (null !== $upcomingTrack) {
            $this->stationQueueRepository->trackPlayed($station, $upcomingTrack);
            $newSong = SongHistory::fromQueue($upcomingTrack);
        } else {
            $newSong = new SongHistory($station, $song);
        }

        $this->changeCurrentSong($station, $newSong);
    }

    public function updateListenersFromNowPlaying(
        Station $station,
        int $listeners
    ): SongHistory {
        $currentSong = $station->current_song;
        if (null === $currentSong) {
            throw new RuntimeException('No track to update.');
        }

        $currentSong->addDeltaPoint($listeners);
        $this->em->persist($currentSong);
        $this->em->flush();

        return $currentSong;
    }

    public function isDifferentFromCurrentSong(
        Station $station,
        SongInterface $toCompare
    ): bool {
        $currentSong = $station->current_song;
        return !(null !== $currentSong) || $currentSong->song_id !== $toCompare->song_id;
    }

    public function changeCurrentSong(
        Station $station,
        SongHistory $newCurrentSong
    ): SongHistory {
        $previousCurrentSong = $station->current_song;

        if (null !== $previousCurrentSong) {
            // Wrapping up processing on the previous SongHistory item (if present).
            $previousCurrentSong->playbackEnded();

            $previousCurrentSong->unique_listeners = $this->listenerRepository->getUniqueListeners(
                $station,
                $previousCurrentSong->timestamp_start,
                Time::nowUtc()
            );

            $this->em->persist($previousCurrentSong);
        }

        $newCurrentSong->setListenersFromLastSong($previousCurrentSong);
        $newCurrentSong->updateVisibility();

        $currentStreamer = $station->current_streamer;
        if (null !== $currentStreamer) {
            $newCurrentSong->streamer = $currentStreamer;
        }

        $this->em->persist($newCurrentSong);

        $station->current_song = $newCurrentSong;
        $this->em->persist($station);

        return $newCurrentSong;
    }

    /**
     * @param Station $station
     * @param DateTimeImmutable $start
     * @param DateTimeImmutable $end
     *
     * @return array{int, int, float}
     */
    public function getStatsByTimeRange(Station $station, DateTimeImmutable $start, DateTimeImmutable $end): array
    {
        $historyTotals = $this->em->createQuery(
            <<<'DQL'
                SELECT AVG(sh.listeners_end) AS listeners_avg, MAX(sh.listeners_end) AS listeners_max,
                    MIN(sh.listeners_end) AS listeners_min
                FROM App\Entity\SongHistory sh
                WHERE sh.station = :station
                AND sh.timestamp_end >= :start
                AND sh.timestamp_start <= :end
            DQL
        )->setParameter('station', $station)
            ->setParameter('start', $start)
            ->setParameter('end', $end)
            ->getSingleResult();

        $min = (int)$historyTotals['listeners_min'];
        $max = (int)$historyTotals['listeners_max'];
        $avg = round((float)$historyTotals['listeners_avg'], 2);

        return [$min, $max, $avg];
    }

    public function getEarliestRecordTime(): ?CarbonImmutable
    {
        $earliestRecord = $this->em->createQuery(
            <<<'DQL'
                SELECT sh
                FROM App\Entity\SongHistory sh
                ORDER BY sh.timestamp_start ASC
            DQL
        )->setMaxResults(1)
            ->getOneOrNullResult();

        return ($earliestRecord instanceof SongHistory)
            ? Time::toUtcCarbonImmutable($earliestRecord->timestamp_start)
            : null;
    }

    public function cleanup(int $daysToKeep): void
    {
        $threshold = Time::nowUtc()->subDays($daysToKeep);

        $this->em->createQuery(
            <<<'DQL'
                DELETE FROM App\Entity\SongHistory sh
                WHERE sh.timestamp_start <= :threshold
            DQL
        )->setParameter('threshold', $threshold)
            ->execute();
    }
}
