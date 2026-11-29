<?php

declare(strict_types=1);

namespace App\Sync\Task;

use App\Entity\Enums\PlaylistOrders;
use App\Entity\Enums\PlaylistSources;
use App\Entity\Repository\SongHistoryRepository;
use App\Entity\Repository\StationPlaylistMediaRepository;
use App\Entity\Station;
use App\Entity\StationPlaylist;
use App\Entity\StationPlaylistMedia;
use App\Message\WritePlaylistFileMessage;
use App\Utilities\Time;
use DateTimeImmutable;
use Symfony\Component\Filesystem\Filesystem;
use Symfony\Component\Messenger\MessageBus;

/**
 * Refreshes the Gospel Hits Top Hits chart every Saturday at 09:00 station time.
 *
 * The chart playlist is written in countdown order (10th through 1st).
 * The opening playlist announces #10; the bridge playlist must contain at
 * least nine sequential position announcements (#9 through #1).
 */
final class UpdateTopHitsPlaylistTask extends AbstractTask
{
    private const string STATION_SHORT_NAME = 'gospelhits';
    private const string TOP_HITS_SHORT_NAME = 'top_hits';
    private const string OPENING_SHORT_NAME = 'abertura_top_hits';
    private const string RANK_CALLS_SHORT_NAME = 'vhts__top_hits';
    private const int REQUIRED_SONGS = 10;
    private const int REQUIRED_RANK_CALLS = 9;

    public function __construct(
        private readonly SongHistoryRepository $historyRepo,
        private readonly StationPlaylistMediaRepository $playlistMediaRepo,
        private readonly MessageBus $messageBus,
        private readonly Filesystem $filesystem,
    ) {
    }

    public static function getSchedulePattern(): string
    {
        // The task checks station-local time internally; this runs at minute 0 hourly.
        return '0 * * * *';
    }

    public function run(bool $force = false): void
    {
        $nowUtc = Time::nowUtc();

        foreach ($this->iterateStations() as $station) {
            if (self::STATION_SHORT_NAME !== $station->short_name || !$station->is_enabled) {
                continue;
            }

            $nowLocal = Time::nowInTimezone($station->getTimezoneObject(), $nowUtc);
            if ('6 9' !== $nowLocal->format('N G')) {
                continue;
            }

            $this->refreshForStation($station, $nowUtc, $nowLocal->format(DATE_ATOM));
        }
    }

    private function refreshForStation(Station $station, DateTimeImmutable $nowUtc, string $runAt): void
    {
        $readyFile = $station->getRadioTempDir() . '/top_hits_ready';
        $this->filesystem->remove($readyFile);

        $topHits = $this->findPlaylist($station, self::TOP_HITS_SHORT_NAME);
        $opening = $this->findPlaylist($station, self::OPENING_SHORT_NAME);
        $rankCalls = $this->findPlaylist($station, self::RANK_CALLS_SHORT_NAME);

        if (
            !($topHits instanceof StationPlaylist)
            || !($opening instanceof StationPlaylist)
            || !($rankCalls instanceof StationPlaylist)
            || !$this->isSongsPlaylist($topHits)
            || !$this->isSongsPlaylist($opening)
            || !$this->isSongsPlaylist($rankCalls)
            || $opening->media_items->count() < 1
            || $rankCalls->order !== PlaylistOrders::Sequential
            || $rankCalls->media_items->count() < self::REQUIRED_RANK_CALLS
        ) {
            $this->logger->warning(
                'Top Hits was not activated: the music, opening, or nine sequential rank-call tracks are not ready.',
                ['station' => $station->short_name]
            );
            return;
        }

        $ranking = $this->historyRepo->getMostPlayedMedia(
            $station,
            $nowUtc->subDays(7),
            self::REQUIRED_SONGS
        );

        if (count($ranking) < self::REQUIRED_SONGS) {
            $this->logger->warning(
                'Top Hits was not activated: fewer than ten eligible songs were played in the last seven days.',
                [
                    'station' => $station->short_name,
                    'eligible_songs' => count($ranking),
                ]
            );
            return;
        }

        // The query returns #1 first; store #10 first so the show counts down.
        $countdown = array_reverse($ranking);
        $rankCallTracks = $rankCalls->media_items->toArray();

        // Interleave the nine recorded calls (#9 through #1) between the ten songs.
        // The opening playlist announces #10 before this ordered playlist begins.
        $orderedMedia = [];
        foreach ($countdown as $index => $media) {
            $orderedMedia[] = $media;

            if ($index < self::REQUIRED_RANK_CALLS) {
                $orderedMedia[] = $rankCallTracks[$index]->media;
            }
        }

        $this->em->wrapInTransaction(function () use ($topHits, $orderedMedia): void {
            $this->playlistMediaRepo->emptyPlaylist($topHits);

            foreach ($orderedMedia as $index => $media) {
                $association = new StationPlaylistMedia($topHits, $media);
                $association->weight = $index + 1;
                $association->is_queued = true;
                $this->em->persist($association);
            }

            $this->em->flush();
        });

        $message = new WritePlaylistFileMessage();
        $message->playlist_id = $topHits->id;
        $this->messageBus->dispatch($message);

        // Liquidsoap checks this marker at the Saturday 10:00 activation.
        $this->filesystem->dumpFile($readyFile, $runAt . PHP_EOL);

        $this->logger->info(
            'Top Hits weekly chart refreshed in countdown order (10 to 1).',
            [
                'station' => $station->short_name,
                'songs' => count($countdown),
                'rank_calls' => self::REQUIRED_RANK_CALLS,
                'playlist_entries' => count($orderedMedia),
                'ready_file' => $readyFile,
            ]
        );
    }

    private function findPlaylist(Station $station, string $shortName): ?StationPlaylist
    {
        foreach ($station->playlists as $playlist) {
            if (StationPlaylist::generateShortName($playlist->name) === $shortName) {
                return $playlist;
            }
        }

        return null;
    }

    private function isSongsPlaylist(?StationPlaylist $playlist): bool
    {
        return $playlist instanceof StationPlaylist
            && $playlist->is_enabled
            && PlaylistSources::Songs === $playlist->source;
    }
}
