# Finding facts in the game code (for writers)

The decompiled 0.77.5 scripts are in `../work/game/*.rpy` (Ren'Py script + Python). Useful
places, roughly in order of usefulness:

| where | what you learn |
|---|---|
| `data/generated/events.yaml` | **every scene**: where it triggers (`triggers`: location + conditions, from `scheduler.rpy`) and what it does (`story_flags`, `affinity` changes, `items_gained`, `unlocks`, `leads_to`, `schedules`). `when:` lists the branch or choice an effect depends on. Search it by character or location id. |
| `data/generated/fortune_hints.yaml` | the fortune teller's relationship hints with conditions. These are the developer's own walkthrough. |
| `data/generated/quest_log.yaml` | every in-game journal line and when it shows |
| `data/generated/characters.yaml` | relationship characters and the maximum bond level in this version |
| `data/generated/items.yaml`, `locations.yaml`, `enemies.yaml`, `shops.yaml`, `formulas.yaml`, `fusions.yaml` | names, prices, descriptions, stats, drop tables, enemy elements, shop stock conditions |
| `../work/game/scheduler.rpy` | the conditions that queue each event (raw) |
| `../work/game/renpy_events_<name>.rpy` | the scenes themselves: menus (`"Option text":`), `if` branches, `affinity_inc` (bond up), `flag_list.add("event_x", "N_description")` (story stage N), `got_item(...)` |
| `../work/game/renpy_events_fortuneteller.rpy`, `renpy_events_barkeeper.rpy` | in-game hints |
| `../work/game/screens_quests.rpy` | quest log texts |
| `../work/game/npc_locations*.rpy` | where/when NPCs can be found |
| `../work/game/renpy_reset_day.rpy` | daily shop restocking, what appears when |
| `../work/game/bondlinks_relationships.rpy` | when characters can join the party, be romanced or fought |
| `../work/pdf/guide.txt` | the old guide's text with `=== PAGE n ===` markers |
| `assets/pdf/pages/pNNN.png` | picture of old PDF page NNN |

Reading conditions:

* `affinity_get(e_x)` is the relationship (bond, ♡) value. The bar stops at x.9 until a story
  event pushes it to the next whole number.
* `flag_list.get_value_prefixnum("event_x")` is the storyline stage number of character x.
  The stage names (`"5_got_gold_pendant"`) are in events.yaml → `story_flags`.
* `scheduler_has_run("events_x")`: event x has happened. `scheduler_day_run(x) < int(get_day_num())`:
  at least one day has passed since then.
* `scheduler_add(l_place, "events_x")`: event x will play the next time you visit l_place
  (the event "waits" at that location).
* `get_location_enemies(None, l_x)[0][0].read_times_won() >= 3`: you won 3+ battles at l_x.
* `is_equiped(i_x)`: item equipped. `count_item(i_x) > 0`: item in inventory.
* `npc_can_be_found(e_x)`: the character is at their usual place (not possessed, not missing).
* `time_between(("22:00","06:00"))`: time of day window.

Search tips: `grep -n "events_some_label" ../work/game/*.rpy` finds the scene and who triggers
it. `grep -n "affinity_inc(e_ghost" ../work/game/*.rpy` finds what raises Nel's bond.

## Lewd attacks, climax and missable content (code facts, 0.77.5)

Lewd attacks (`arousalspeed` / sexual effect words, see `attacks.py`):

* `renpy_battle.rpy` ~4870: moves with `targetarousalinc`, `targetarousaltopinc` or `targetarousalbottominc`
  in their extra dict call `battle_increase_arousal` -> `attribute_mod(a_lust, value)`. Values in the
  scripts: 7 to 35 (mostly 15 to 30) on a 0 to 100 bar. `get_arousal_value` is called without an area
  there, so clothing does not reduce it. `ep_lust_plus` (cursed pin) doubles it.
* `attribute.rpy` `attribute_get`: Willpower is reduced by `0.4 * lust%`; it is 0 with the Climax status
  (also `s_mesmerized`, `s_trance`, surrender).
* `attribute.rpy` `attribute_mod`/`attribute_set`: at full Lust `s_climax` is added and `a_lewdness` +1;
  `ep_climax_health` heals 25 percent max HP; while climaxing or locked, positive Lust is ignored.
* `enemy.rpy` `enemy_mod_status_duration`: when Climax ends Lust becomes `lust * 0.3 * 0.6667` (a fifth of a
  full bar) and `battle_lustlock_set` blocks Lust for as many turns as climaxes in the fight.
  `ep_climax_cut` doubles Climax's decay (`renpy_battle.rpy` ~7537).
* Break-free odds (`renpy_battle.rpy` ~7570-7700): `attribute_get_perc(a_willpower)`, minimum 0.1
  (`ep_free_soul` 0.5), x0.75 for strong grabs/grabbers, x0.5 vs charm; 1.0 when the grabber itself has
  `s_climax`/`s_climaxcum`. Escape from battle also uses Willpower.
* Defeat: HP 0 with no `force_quit_battle` ends in `jump game_over` (reload). Scripted fights set
  `force_quit_battle` with a winner when Celica climaxes while surrendering (Mirania, Doppelganger,
  Noctriel, Demon of Lust, Cursed Citadel enemies, ...) and play that winner's scene instead.
* `pass_time.rpy` ~203 and `renpy_battle.rpy` ~7453: Lust fades 20-15*Lewdness% per time step and
  5-4*Lewdness% per battle turn (not while climaxing or petrified). Sedative/Lust potions target `a_lust`.
* Lewdness gates: `achievement.rpy` Mating Season (Lewdness > 0), Nel's/Faylen's Toy and the holy rain
  book need Lewdness >= 30; events add +1 (Glace, Kimiko, Selena, Phantom Pirate), the onsen -1.

Availability (`config/availability.yaml`):

* `achievement.rpy` `update_achievement`/`achievement_activate`: a status of 2 or more is never lowered, and
  conditions are re-evaluated on every `rebuild_achievements`; so state-based ones cannot be lost.
* `events.yaml`: story-stage names that differ at the same number (`event_evie 3`, `event_ghost 1/2`,
  `event_maid 3`, `event_phantompirate 1`, `event_toymaker 5`) are different paths to one stage, not locks.
  `renpy_events_eastgate.rpy` 436-495 is the one choice fork: Evie's spellbook (`evie_lost_cleanse_spellbook`
  vs `evie_took_cleanse_spellbook`), both end in `i_spellbook_cleanse` (`renpy_events_evie.rpy` 3857-3902).
* 17 triggers require a stage with `==`/`<=` that another event could pass first; they are listed as
  unverified.
