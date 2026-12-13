# Changes of the original port that are not applied

## Easy treasures multiplier (`location.rpy`, `location_get_treasure_tuple`)

The ported mod adds, before the rarity table:

```renpy
        if flag_chlist_has("enable_easy_treasures"):
            gold_prob = gold_prob * 50
            silver_prob = silver_prob * 30
```

Not patched, for two reasons:

- It inserts statements into the middle of a function that computes local variables; a late
  `init` block cannot do that without copying the whole function (about 100 lines of the game's
  code), which would also silently undo game fixes after an update.
- In 0.77.5 `flag_chlist_has()` is a stub that always returns `False`, so the added code never
  runs. The behaviour is identical without it. If a future game version implements the flag,
  this needs revisiting (the test snapshot records this as a `skipped` target).

The other change in the same function (`10000` to `4000`) is applied by `mclg_patch_int_const`.
