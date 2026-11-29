<?php

declare(strict_types=1);

namespace App\Sync\Task;

use App\Entity\Enums\PlaylistSources;
use App\Entity\Repository\SongHistoryRepository;
use App\Entity\Repository\StationPlaylistMediaRepository;
use App\Entity\Station;
use App\Entity\StationMedia;
use App\Entity\StationPlaylist;
use App\Entity\StationPlaylistMedia;
use App\Message\WritePlaylistFileMessage;
use App\Utilities\Time;
use DateTimeImmutable;
use Symfony\Component\Filesystem\Filesystem;
use Symfony\Component\Messenger\MessageBus;

/**
 * Refreshes the Gospel Hits Top Hits show every Saturday at 09:00 station time.
 *
 * The generated playlist contains 10 chart songs and 3 program highlights.
 * Each of the 13 audio IDs is immediately followed by its selected song.
 * The first six chart positions are completed before the commercial break.
 */
final class UpdateTopHitsPlaylistTask extends AbstractTask
{
    private const string STATION_SHORT_NAME = 'gospelhits';
    private const string TOP_HITS_SHORT_NAME = 'top_hits';
    private const string OPENING_SHORT_NAME = 'abertura_top_hits';
    private const string VHTS_SHORT_NAME = 'vhts__top_hits';

    private const int REQUIRED_SONGS = 10;
    private const int REQUIRED_VHTS = 13;
    private const int CHART_WINDOW_DAYS = 7;
    private const int HIGHLIGHT_WINDOW_DAYS = 30;
    private const int MIN_AUDIENCE_PLAYS = 3;

    /** @var array<string, string> */
    private const RANK_VHTS = [
        'vht1' => 'radio gospel hits - vht1',
        'vht2' => 'radio gospel hits - vht2',
        'vht3' => 'radio gospel hits - vht3',
        'vht4' => 'radio gospel hits - vht4',
        'vht5' => 'radio gospel hits - vht5',
        'vht6' => 'radio gospel hits - vht6',
        'vht7' => 'radio gospel hits - vht7',
        'vht8' => 'radio gospel hits - vht8',
        'vht9' => 'radio gospel hits - vht9',
        'vht10' => 'radio gospel hits - vht10',
    ];

    /** @var array<string, string> */
    private const HIGHLIGHT_VHTS = [
        'classic_hits' => 'radio gospel hits - destaque classic hits',
        'gospel_beats' => 'radio gospel hits - destaque gospel beats',
        'gospel_club' => 'radio gospel hits - destaque gospel club',
    ];

    /** @var array<string, string> */
    private const HIGHLIGHT_PLAYLISTS = [
        'classic_hits' => 'classic_hits',
        'gospel_beats' => 'gospel_beats',
        'gospel_club' => 'gospel_club',
    ];

    /**
     * Program windows from the active Gospel Hits weekly schedule.
     * Weekdays use ISO numbering: Monday=1 through Sunday=7.
     *
     * @var array<string, array{days: int[], start: string, end: string}>
     */
    private const HIGHLIGHT_WINDOWS = [
        'classic_hits' => ['days' => [1, 2, 3, 4, 5, 6], 'start' => '13:00', 'end' => '14:00'],
        'gospel_beats' => ['days' => [1, 2, 3, 4, 5, 6], 'start' => '14:00', 'end' => '15:00'],
        'gospel_club' => ['days' => [5, 6], 'start' => '21:00', 'end' => '00:00'],
    ];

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
        $vhtsPlaylist = $this->findPlaylist($station, self::VHTS_SHORT_NAME);

        if (
            !($topHits instanceof StationPlaylist)
            || !($opening instanceof StationPlaylist)
            || !($vhtsPlaylist instanceof StationPlaylist)
            || !$this->isSongsPlaylist($topHits)
            || !$this->isSongsPlaylist($opening)
            || !$this->isSongsPlaylist($vhtsPlaylist)
            || $opening->media_items->count() < 1
            || $vhtsPlaylist->media_items->count() < self::REQUIRED_VHTS
        ) {
            $this->logger->warning(
                'Top Hits was not activated: the chart, opening, or 13-track VHTs playlist is not ready.',
                ['station' => $station->short_name]
            );
            return;
        }

        $vhtTracks = [];
        foreach (self::RANK_VHTS as $key => $expectedName) {
            $media = $this->findMediaByName($vhtsPlaylist, $expectedName);
            if (!$media instanceof StationMedia) {
                $this->logger->warning(
                    'Top Hits was not activated: a ranking VHT is missing from the VHTs – Top Hits playlist.',
                    ['station' => $station->short_name, 'missing_vht' => $expectedName]
                );
                return;
            }

            $vhtTracks[$key] = $media;
        }

        foreach (self::HIGHLIGHT_VHTS as $key => $expectedName) {
            $media = $this->findMediaByName($vhtsPlaylist, $expectedName);
            if (!$media instanceof StationMedia) {
                $this->logger->warning(
                    'Top Hits was not activated: a program-highlight VHT is missing from the VHTs – Top Hits playlist.',
                    ['station' => $station->short_name, 'missing_vht' => $expectedName]
                );
                return;
            }

            $vhtTracks['destaque_' . $key] = $media;
        }

        $ranking = $this->historyRepo->getMostPlayedMedia(
            $station,
            $nowUtc->subDays(self::CHART_WINDOW_DAYS),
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

        $usedMediaIds = [];
        foreach ($ranking as $media) {
            $usedMediaIds[$media->id] = true;
        }

        $highlights = [];
        foreach (self::HIGHLIGHT_PLAYLISTS as $program => $playlistShortName) {
            $programPlaylist = $this->findPlaylist($station, $playlistShortName);
            if (
                !($programPlaylist instanceof StationPlaylist)
                || !$this->isSongsPlaylist($programPlaylist)
                || $programPlaylist->media_items->count() < 1
            ) {
                $this->logger->warning(
                    'Top Hits was not activated: a program music playlist for highlights is not ready.',
                    ['station' => $station->short_name, 'program' => $program]
                );
                return;
            }

            $playWindows = $this->getProgramPlayWindows($station, $nowUtc, $program);
            $selection = $this->selectHighlight(
                $station,
                $programPlaylist,
                $playWindows,
                array_map('intval', array_keys($usedMediaIds))
            );

            if (null === $selection) {
                $this->logger->warning(
                    'Top Hits was not activated: no eligible highlight song was found for a program.',
                    ['station' => $station->short_name, 'program' => $program]
                );
                return;
            }

            $highlights[$program] = $selection;
            $usedMediaIds[$selection['media']->id] = true;
        }

        // The global ranking is returned #1 first; store it as a countdown (#10 to #1).
        $countdown = array_reverse($ranking);

        // The first eight pairs contain six chart songs and two highlights.
        // Therefore the Liquidsoap callback inserts the commercial break after pair eight.
        $orderedPairs = [
            ['vht10', $countdown[0]],
            ['vht9', $countdown[1]],
            ['destaque_classic_hits', $highlights['classic_hits']['media']],
            ['vht8', $countdown[2]],
            ['vht7', $countdown[3]],
            ['destaque_gospel_beats', $highlights['gospel_beats']['media']],
            ['vht6', $countdown[4]],
            ['vht5', $countdown[5]],
            ['destaque_gospel_club', $highlights['gospel_club']['media']],
            ['vht4', $countdown[6]],
            ['vht3', $countdown[7]],
            ['vht2', $countdown[8]],
            ['vht1', $countdown[9]],
        ];

        $orderedMedia = [];
        foreach ($orderedPairs as [$vhtName, $song]) {
            $orderedMedia[] = $vhtTracks[$vhtName];
            $orderedMedia[] = $song;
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
            'Top Hits weekly chart and three program highlights refreshed.',
            [
                'station' => $station->short_name,
                'chart_songs' => count($ranking),
                'highlight_songs' => count($highlights),
                'playlist_entries' => count($orderedMedia),
                'highlight_selection' => [
                    'classic_hits' => [
                        'media_id' => $highlights['classic_hits']['media']->id,
                        'criterion' => $highlights['classic_hits']['criterion'],
                    ],
                    'gospel_beats' => [
                        'media_id' => $highlights['gospel_beats']['media']->id,
                        'criterion' => $highlights['gospel_beats']['criterion'],
                    ],
                    'gospel_club' => [
                        'media_id' => $highlights['gospel_club']['media']->id,
                        'criterion' => $highlights['gospel_club']['criterion'],
                    ],
                ],
                'ready_file' => $readyFile,
            ]
        );
    }

    /**
     * Select by average audience when at least three sampled plays exist.
     * Fall back to play count, always avoiding chart/highlight duplicates when possible.
     *
     * @param array<array{start: DateTimeImmutable, end: DateTimeImmutable}> $playWindows
     * @param int[] $excludeMediaIds
     * @return array{media: StationMedia, criterion: string}|null
     */
    private function selectHighlight(
        Station $station,
        StationPlaylist $playlist,
        array $playWindows,
        array $excludeMediaIds
    ): ?array {
        $audienceRanked = $this->historyRepo->getMostListenedMediaInPlaylist(
            $station,
            $playlist,
            $playWindows,
            $excludeMediaIds,
            self::MIN_AUDIENCE_PLAYS,
            10
        );

        if ($audienceRanked !== []) {
            return ['media' => $audienceRanked[0], 'criterion' => 'average_audience'];
        }

        $playRanked = $this->historyRepo->getMostPlayedMediaInPlaylist(
            $station,
            $playlist,
            $playWindows,
            $excludeMediaIds,
            10
        );

        if ($playRanked !== []) {
            return ['media' => $playRanked[0], 'criterion' => 'play_count_fallback'];
        }

        // If every eligible song is already in the chart or another highlight,
        // allow a repeat rather than dropping the program highlight altogether.
        $audienceRanked = $this->historyRepo->getMostListenedMediaInPlaylist(
            $station,
            $playlist,
            $playWindows,
            [],
            self::MIN_AUDIENCE_PLAYS,
            10
        );

        if ($audienceRanked !== []) {
            return ['media' => $audienceRanked[0], 'criterion' => 'average_audience_repeat'];
        }

        $playRanked = $this->historyRepo->getMostPlayedMediaInPlaylist(
            $station,
            $playlist,
            $playWindows,
            [],
            10
        );

        if ($playRanked !== []) {
            return ['media' => $playRanked[0], 'criterion' => 'play_count_repeat'];
        }

        return null;
    }


    /**
     * Build UTC intervals for the program's actual station-local airtime.
     *
     * @return array<array{start: DateTimeImmutable, end: DateTimeImmutable}>
     */
    private function getProgramPlayWindows(
        Station $station,
        DateTimeImmutable $nowUtc,
        string $program
    ): array {
        $config = self::HIGHLIGHT_WINDOWS[$program] ?? null;
        if (null === $config) {
            return [];
        }

        $timezone = $station->getTimezoneObject();
        $nowLocal = Time::nowInTimezone($timezone, $nowUtc);
        $day = $nowLocal->modify('-' . self::HIGHLIGHT_WINDOW_DAYS . ' days')->setTime(0, 0);
        $windows = [];

        while ($day <= $nowLocal) {
            $weekday = (int)$day->format('N');
            if (in_array($weekday, $config['days'], true)) {
                $date = $day->format('Y-m-d');
                $windowStartLocal = new DateTimeImmutable($date . ' ' . $config['start'], $timezone);
                $windowEndLocal = new DateTimeImmutable($date . ' ' . $config['end'], $timezone);
                if ($windowEndLocal <= $windowStartLocal) {
                    $windowEndLocal = $windowEndLocal->modify('+1 day');
                }

                if ($windowStartLocal < $nowLocal) {
                    if ($windowEndLocal > $nowLocal) {
                        $windowEndLocal = $nowLocal;
                    }

                    if ($windowEndLocal > $windowStartLocal) {
                        $windows[] = [
                            'start' => Time::toUtcCarbonImmutable($windowStartLocal),
                            'end' => Time::toUtcCarbonImmutable($windowEndLocal),
                        ];
                    }
                }
            }

            $day = $day->modify('+1 day');
        }

        return $windows;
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

    private function findMediaByName(StationPlaylist $playlist, string $expectedName): ?StationMedia
    {
        $expected = $this->normalizeMediaName($expectedName);

        foreach ($playlist->media_items as $playlistMedia) {
            $media = $playlistMedia->media;
            $pathName = pathinfo(basename($media->path), PATHINFO_FILENAME);
            $titleName = (string)$media->title;

            if (
                $expected === $this->normalizeMediaName($pathName)
                || $expected === $this->normalizeMediaName($titleName)
            ) {
                return $media;
            }
        }

        return null;
    }

    private function normalizeMediaName(string $name): string
    {
        return preg_replace('/[^a-z0-9]/', '', mb_strtolower($name)) ?? '';
    }
}
