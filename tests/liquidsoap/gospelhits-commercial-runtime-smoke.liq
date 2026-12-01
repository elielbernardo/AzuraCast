# Runtime test against the exact versioned schedule loaded by the existing smoke harness.
# The full weekly graph has a known static source baseline above Liquidsoap's default threshold.
# Keep the warning enabled, but above that baseline; the isolated stress test uses the default.
settings.clock.leak_warning := 500
%include "/tests/gospelhits-schedule-smoke.liq"

def gh_test_contains(value, values) =
  list.exists(fun (item) -> item == value, values)
end

test_ads = playlist.files(
  mime_type="audio/x-mpegurl",
  "/var/azuracast/stations/gospelhits/playlists/playlist_compartilhado___comerciais___anuncios.m3u"
)
test_vhts = playlist.files(
  mime_type="audio/x-mpegurl",
  "/var/azuracast/stations/gospelhits/playlists/playlist_compartilhado___comerciais___vhts_entre_comerciais.m3u"
)
selected = gh_selecionar_anuncios_com_vhts()

# Confirma a normalizacao do formato annotate: sem depender de starts_with.
assert(
  gh_path_key("annotate:extinf_duration=\"30\",song=\"Spot 1\":/tmp/gh-smoke-ad-1.mp3")
  == "/tmp/gh-smoke-ad-1.mp3"
)
assert(
  gh_path_key("/tmp/gh-smoke-ad-1.mp3")
  == "/tmp/gh-smoke-ad-1.mp3"
)

log("GOSPEL HITS DEBUG: ads=" ^ string(list.length(test_ads)) ^ ", unique_ads=" ^ string(list.length(gh_unique_paths(test_ads))) ^ ", vhts=" ^ string(list.length(test_vhts)) ^ ", unique_vhts=" ^ string(list.length(gh_unique_paths(test_vhts))))
list.iter(fun (item) -> log("GOSPEL HITS DEBUG AD PATH: " ^ item), test_ads)
list.iter(fun (item) -> log("GOSPEL HITS DEBUG UNIQUE AD PATH: " ^ item), gh_unique_paths(test_ads))
assert(gh_path_key(list.hd(test_ads)) == gh_path_key(list.nth(test_ads, 3)))
assert(gh_path_key(list.hd(test_vhts)) == gh_path_key(list.nth(test_vhts, 2)))
assert(gh_path_key(list.hd(gh_unique_paths(test_ads))) == gh_path_key(list.hd(test_ads)))
list.iter(fun (item) -> log("GOSPEL HITS DEBUG VHT PATH: " ^ item), test_vhts)
list.iter(fun (item) -> log("GOSPEL HITS DEBUG UNIQUE VHT PATH: " ^ item), gh_unique_paths(test_vhts))
assert(list.length(gh_unique_paths(test_ads)) == 3)
assert(list.length(gh_unique_paths(test_vhts)) == 2)
assert(list.length(selected) == 5)

selected_1 = list.hd(selected)
selected_2 = list.hd(list.tl(selected))
selected_3 = list.hd(list.tl(list.tl(selected)))
selected_4 = list.hd(list.tl(list.tl(list.tl(selected))))
selected_5 = list.hd(list.tl(list.tl(list.tl(list.tl(selected)))))

assert(gh_test_contains(selected_1, test_ads))
assert(gh_test_contains(selected_2, test_vhts))
assert(gh_test_contains(selected_3, test_ads))
assert(gh_test_contains(selected_4, test_vhts))
assert(gh_test_contains(selected_5, test_ads))
assert(selected_1 != selected_3)
assert(selected_1 != selected_5)
assert(selected_3 != selected_5)
assert(selected_2 != selected_4)

log("GOSPEL HITS: selection order and uniqueness passed.")

# Verifica o retorno especifico apos a volta compartilhada.
# 1 saida + 5 midias + 1 volta compartilhada + 1 retorno especifico = 8 faixas.
gh_program_return_smoke = gh_bloco_comercial_finito("", "playlist_test_program_return.m3u")
gh_program_return_track_count = ref(0)

def gh_program_return_track_seen(metadata) =
  gh_program_return_track_count := gh_program_return_track_count() + 1
  if gh_program_return_track_count() == 8 then
    log("GOSPEL HITS: program-specific return runtime passed: 8 tracks.")
  end
end

gh_program_return_smoke.on_track(synchronous=true, gh_program_return_track_seen)

# Top Hits has 26 entries. At item 16 it appends BREAK + exit + 5 media +
# return + RETORNO (9 tracks); after item 26 it appends the closeout (1).
# Expected audible track marks: 26 + 9 + 1 = 36.
gh_top_hits_track_count = ref(0)

def gh_top_hits_track_seen(metadata) =
  gh_top_hits_track_count := gh_top_hits_track_count() + 1
  if gh_top_hits_track_count() == 36 then
    log("GOSPEL HITS: Top Hits runtime cycle passed: 36 tracks.")
  end

end

gh_top_hits_musical.on_track(synchronous=true, gh_top_hits_track_seen)


# Reproduz a fonte nativa do AutoDJ e verifica que a rotacao geral nao
# reentra na saida final da grade: a musica continua apos o bloco completo.
# This fixture models the generated playlist_rotacao_geral variable of an
# Advanced playlist. It verifies the schedule wrapper, not real AutoDJ history.
gh_general_rotation_seen = ref(0)
def gh_general_rotation_track_seen(metadata) =
  gh_general_rotation_seen := gh_general_rotation_seen() + 1
  if gh_general_rotation_seen() == 5 then
    log("GOSPEL HITS: Advanced rotation source continuity passed: 5 tracks.")
  end
end
gh_rotacao_geral.on_track(synchronous=true, gh_general_rotation_track_seen)

# Exercise the real Classic Hits entrance source chain: exit, three ads,
# announcement, two VHTs, shared return, opening, then the first music track.
gh_entry_program_smoke = sequence(
  id="gh_entry_program_smoke",
  single_track=false,
  [gh_entrada_classic_hits, once(playlist_classic_hits)]
)
gh_entry_program_seen = ref(0)
gh_entry_program_titles = ref([])
def gh_entry_program_track_seen(metadata) =
  gh_entry_program_seen := gh_entry_program_seen() + 1
  track_title = if metadata["song"] != "" then metadata["song"] else metadata["title"] end
  gh_entry_program_titles := list.append(gh_entry_program_titles(), [track_title])
  log("GOSPEL HITS DEBUG ENTRY TRACK " ^ string(gh_entry_program_seen()) ^ ": " ^ string(metadata))
  if gh_entry_program_seen() == 10 then
    titles = gh_entry_program_titles()
    log("GOSPEL HITS DEBUG ENTRY TITLES: " ^ string(titles))
    assert(list.nth(titles, 0) == "Entry Exit")
    assert(gh_test_contains(list.nth(titles, 1), ["Entry Ad 1", "Entry Ad 2", "Entry Ad 3"]))
    assert(gh_test_contains(list.nth(titles, 2), ["Entry Ad 1", "Entry Ad 2", "Entry Ad 3"]))
    assert(gh_test_contains(list.nth(titles, 3), ["Entry Ad 1", "Entry Ad 2", "Entry Ad 3"]))
    assert(list.nth(titles, 1) != list.nth(titles, 2))
    assert(list.nth(titles, 1) != list.nth(titles, 3))
    assert(list.nth(titles, 2) != list.nth(titles, 3))
    assert(list.nth(titles, 4) == "Classic Hits Announcement")
    assert(gh_test_contains(list.nth(titles, 5), ["Entry VHT 1", "Entry VHT 2"]))
    assert(gh_test_contains(list.nth(titles, 6), ["Entry VHT 1", "Entry VHT 2"]))
    assert(list.nth(titles, 5) != list.nth(titles, 6))
    assert(list.nth(titles, 7) == "Entry Return")
    assert(list.nth(titles, 8) == "Classic Hits Opening")
    assert(list.nth(titles, 9) == "Classic Hits First Music")
    log("GOSPEL HITS: special-program entrance order and opening runtime passed: exit, 3 unique ads, announcement, 2 unique VHTs, return, opening, first music.")
  end
end
gh_entry_program_smoke.on_track(synchronous=true, gh_entry_program_track_seen)

gh_runtime_source = sequence(
  id="gh_commercial_and_top_hits_runtime_smoke",
  merge=false,
  single_track=false,
  [gh_program_return_smoke, gh_top_hits_musical, gh_rotacao_geral, gh_entry_program_smoke]
)

gh_runtime_track_count = ref(0)

def gh_runtime_track_seen(metadata) =
  gh_runtime_track_count := gh_runtime_track_count() + 1
  if gh_runtime_track_count() == 59 then
    log("GOSPEL HITS: runtime smoke passed: 8 program-return + 36 Top Hits/commercial + 5 Advanced-rotation + 10 program-entry tracks.")
    shutdown()
  end
end

gh_runtime_source.on_track(synchronous=true, gh_runtime_track_seen)

output.dummy(
  id="gh_runtime_smoke_output",
  fallible=true,
  gh_runtime_source
)
