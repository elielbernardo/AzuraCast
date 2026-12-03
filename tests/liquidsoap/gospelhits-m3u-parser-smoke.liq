# Runtime test for Liquidsoap 2.4.6 M3U parsing and unique commercial selection.
# The fixtures include M3U headers and EXTINF metadata; only media paths
# must be returned by playlist.files().

def gh_unique_paths(arquivos) =
  list.fold(
    fun (unicos, arquivo) ->
      if list.exists(fun (existente) -> existente == arquivo, unicos) then
        unicos
      else
        list.append(unicos, [arquivo])
      end,
    [],
    arquivos
  )
end

ads = playlist.files(
  mime_type="audio/x-mpegurl",
  "/tmp/gh-smoke-commercials.m3u"
)
jingles = playlist.files(
  mime_type="audio/x-mpegurl",
  "/tmp/gh-smoke-jingles.m3u"
)

unique_ads = gh_unique_paths(list.append(ads, [list.hd(ads)]))
unique_jingles = gh_unique_paths(list.append(jingles, [list.hd(jingles)]))

assert(list.length(ads) == 3)
assert(list.length(jingles) == 2)
assert(list.length(unique_ads) == 3)
assert(list.length(unique_jingles) == 2)

log("GOSPEL HITS: M3U parser and duplicate-media filtering passed.")
shutdown()
