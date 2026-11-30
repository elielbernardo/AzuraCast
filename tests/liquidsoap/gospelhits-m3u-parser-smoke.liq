# Runtime test for Liquidsoap 2.4.6 M3U parsing.
# The fixtures include M3U headers and EXTINF metadata; only media paths
# must be returned by playlist.files().
ads = playlist.files(
  mime_type="audio/x-mpegurl",
  "/tmp/gh-smoke-commercials.m3u"
)
jingles = playlist.files(
  mime_type="audio/x-mpegurl",
  "/tmp/gh-smoke-jingles.m3u"
)

assert(list.length(ads) == 3)
assert(list.length(jingles) == 2)

log("GOSPEL HITS: Liquidsoap M3U parser returned 3 ads and 2 jingles.")
shutdown()
