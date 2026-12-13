# Writing style

This guide continues **shadow's** PDF guide (up to 0.67.009). Readers are players, not
programmers. Write the way the PDF does:

* Second person, practical and direct: "go to the guild, talk to Bert, an event will
  trigger", "let a day pass (sleep)", "you need to be level 50 or higher".
* The PDF's section shapes:
  * **Location**: picture, *How to unlock*, *Drop list* (`auto: drops`), *Events* (dash list).
  * **Shop / place**: what the place is and how it unlocks, item list with prices (`auto: shop`), *Events*.
  * **Character**: picture, *Meeting conditions*, *Enemy drop*, *Perks*,
    *Events with other characters*, *Increase relationship method*, *Relationship levels*
    (`levels:` rows like "1.9 – 2: …"), *Hidden events*, then "As of version 0.77.5 this is as far
    as her relationship goes".
  * **Enemy**: picture, `auto: enemy` (type, best and worst spells, location), *Status ailments*, *Notes*.
  * **Special quest**: short intro, numbered `steps:`, rewards.
* Keep shadow's wording where it is still true. Fix obvious typos, but don't rewrite the voice.
* When the 0.77 code says something different (a level, an order, a new requirement), correct
  the text. Mark new or changed parts with `since: "0.77"` on the block, list item or level row.
  Give a whole new section `since: "0.77"`. Give an old section you checked `updated: "0.77"`.
* Replace "As of version 0.67.009 …" with the current version, **0.77.5**.
* Never put code in the text: no variable names, flags, label names or conditions. Translate
  them into what the player sees and does. For example, `affinity_get(e_ghost) == 4.9 and
  flag … == 2` becomes "once her relationship bar is full at 4.9, return home early".
  Game ids appear only inside `[[ ]]` links.
* Be concrete about requirements: level, time of day, item to equip, days to wait, who must
  be in the party, which other relationship must be at what level.
* It's an adult game. Describe scenes as briefly and matter-of-factly as the PDF does.
  The guide explains *how to trigger* things. It doesn't retell the scenes.
* Don't guess. If the code doesn't make something clear, say so plainly ("the exact trigger
  is random, keep exploring") or leave it out.
