# MCLG mod for Town of Magic 0.77.5, as a patch file.
#
# Original MCLG mod by Fantasmic. Ported to 0.77.5 as a patch file by Patchez.
# Drop this file (and the images/ folder) into the game's game/ folder. It contains none of the
# game's code: it changes values after the game has defined them, and wraps three labels with
# config.label_overrides. If a game update renames something the patch relies on, it logs a
# line starting with "MCLG:" to log.txt and leaves that part alone.
#
# Every change can be switched on and off in game: right-click (or Esc) to open the game menu and
# press the "MCLG mod" button. The choice is stored in `persistent` (the same for every save).

init 999 python:
    import types

    # ---- data: the changes, as tables (checked by mods/mclg/tests) ----------------------

    # The switches: (key, title, what it does). All default to on (= Fantasmic's MCLG).
    MCLG_FEATURES = [
        ("rewards", "More rewards",
         "Coin, XP and SP rewards of 37 enemies (and their colour variants) x1.5."),
        ("soul_gems", "More soul gems",
         "Soul gem drops of 9 enemies raised (5 to 8, 10 to 15)."),
        ("treasure", "More treasure",
         "Silver and gold chests are more common (\"common\" weight 4000 instead of 10000)."),
        ("outfits", "Extra outfits",
         "Bra only, Panties only, Topless, Nude, ... are given at the daily reset. "
         "Turning this off only stops new ones; the ones you have stay."),
        ("glace", "Weaker Glace",
         "Glace (the ice armor boss) has 1.1 times the base HP instead of 1.5 times."),
        ("lust", "Enemies climax faster",
         "Enemies gain twice the arousal from their own lewd attacks (22 attacks of 17 "
         "enemies), so those scenes end sooner."),
    ]

    # Enemies whose coin / xp / sp rewards are multiplied (soul gems are set, see below).
    MCLG_REWARD_MULT = 1.5
    MCLG_REWARD_ENEMIES = [
        "e_slime_A",
        "e_giantslime",
        "e_hugeslime_A",
        "e_hornet_A",
        "e_jellyfish_A",
        "e_rockspitter_A",
        "e_fireray_A",
        "e_darkfairy_A",
        "e_spider_A",
        "e_darkknight_A",
        "e_lamia_A",
        "e_cyclopus_A",
        "e_mastercyclopus",
        "e_mindflayer",
        "e_icearmor",
        "e_icearmorglace",
        "e_alraune_A",
        "e_anubis_A",
        "e_mimicchest",
        "e_manastalker_A",
        "e_beegirl_A",
        "e_golem_A",
        "e_firegolem_A",
        "e_icegolem_A",
        "e_undead_A",
        "e_cellshroom_A",
        "e_darkcape_A",
        "e_noxtar_A",
        "e_voidgazer_A",
        "e_grimmerock_A",
        "e_blightbloom_A",
        "e_tentaknight_A",
        "e_umbralgroper_A",
        "e_firewyvern_A",
        "e_cephrina",
        "e_bellona",
        "e_vorath",
    ]
    MCLG_SOUL_GEMS = {"e_undead_A": 8, "e_cellshroom_A": 15, "e_darkcape_A": 8, "e_noxtar_A": 8,
                      "e_voidgazer_A": 8, "e_grimmerock_A": 8, "e_blightbloom_A": 8,
                      "e_tentaknight_A": 8, "e_umbralgroper_A": 8}

    # Glace: (enemy, key of its `extra` dict, new value). The game multiplies the enemy's base HP.
    MCLG_GLACE = ("e_icearmorglace", "maxhp_multi", 1.1)

    # Enemy lust: every attack whose extras dict has this key (the arousal the ENEMY gains from
    # its own attack) gets it multiplied. A rule, not a list, so it follows game updates:
    # `tom-lust` lists what the rule hits in a game version. The extras dict is item 15 of a
    # move tuple (see the game's unpack_move).
    MCLG_LUST_FIELD = "activearousalinc"
    MCLG_LUST_MULT = 2
    MCLG_MOVE_EXTRA = 15

    # (function, old constant, new constant, how many times the constant must occur):
    # treasure rarity weights, "common" = 10000 - ... becomes 4000 - ...
    MCLG_CONST_PATCHES = [
        ("explore_vars", 10000, 4000, 1),
        ("location_get_treasure_tuple", 10000, 4000, 1),
    ]

    # Daily reset: (item that must exist, [(operation, item to add/remove from the inventory)]).
    MCLG_RESET_DAY = [
        ("i_bra", [("add", "i_hackbra"), ("rem", "i_hackbra"), ("add", "i_topless"),
                   ("add", "i_bottomless"), ("add", "i_nude"), ("rem", "i_nude"),
                   ("add", "i_barefoot"), ("add", "i_braless"), ("add", "i_commando"),
                   ("add", "i_speedster")]),
        ("i_demonicbra", [("add", "i_demonicbraonly"), ("rem", "i_demonicbraonly")]),
        ("i_panties", [("add", "i_pantiesonly"), ("rem", "i_pantiesonly")]),
        ("i_demonicpanties", [("add", "i_demonicpantiesonly"), ("rem", "i_demonicpantiesonly")]),
    ]

    # About screen: text inserted before ANCHOR.
    MCLG_ABOUT_ANCHOR = "{b}French Translations by{/b}"
    MCLG_ABOUT_INSERT = "{b}MCLG Mod by {/b} {color=#d800ff}Fantasmic{/color}\n\n{b}MCLG patch port by {/b} {color=#d800ff}Patchez{/color}\n\n"

    # Game menu screens that get the "MCLG mod" button.
    MCLG_MENU_SCREENS = ("preferences", "save", "load", "history", "about", "help", "mclg_menu")

    # ---- switches ---------------------------------------------------------------------------

    def mclg_log(msg):
        renpy.write_log("MCLG: " + msg)

    def mclg_on(key):
        """Is the switch on? (default: on; stored in persistent, so shared by all saves)"""
        flags = getattr(persistent, "mclg_flags", None)
        return flags.get(key, True) if isinstance(flags, dict) else True

    def mclg_set(key, value):
        flags = dict(getattr(persistent, "mclg_flags", None) or {})
        flags[key] = bool(value)
        persistent.mclg_flags = flags

    # ---- the originals the mod replaced (kept in the save, so a switch can undo it) ---------
    #
    # store.mclg_state maps "<kind>:<what>" to the original value. The game re-initialises an
    # enemy from scratch whenever it fights (initialize_variables_enemies), which gives the
    # vanilla values again; mclg_forget drops those records and the sync applies the mod anew.

    def mclg_records():
        st = getattr(store, "mclg_state", None)
        if not isinstance(st, dict):
            st = {}
            store.mclg_state = st
        return st

    def mclg_enemy_names():
        return sorted(k for k, v in vars(store).items() if k.startswith("e_") and isinstance(v, Enemy))

    def mclg_forget(init_enemy_list):
        """The game just re-initialised these enemies (all of them if the list is empty)."""
        st = mclg_records()
        if len(init_enemy_list) == 0:
            st.clear()
            return
        names = set(n for n in mclg_enemy_names() if any(getattr(store, n) is e for e in init_enemy_list))
        for key in list(st):
            if key.split(":", 1)[1].split("#", 1)[0] in names:
                del st[key]

    # ---- rewards ----------------------------------------------------------------------------

    def mclg_scale_reward(reward, soul_gem=None, mult=MCLG_REWARD_MULT):
        """Return the reward list with coin/xp/sp multiplied and the soul gem count replaced."""
        out = []
        for item, n in reward:
            if item in (i_coin, i_xp, i_sp):
                out.append((item, mult * n if mult != 1 else n))
            elif item is i_soul_gem and soul_gem is not None:
                out.append((item, soul_gem))
            else:
                out.append((item, n))
        return out

    def mclg_sync_rewards():
        # The lists are changed in place: enemies that share the list (colour variants such as
        # e_slime_B = e_slime_A.reward) change with it, as they did in the original mod.
        st = mclg_records()
        mult = MCLG_REWARD_MULT if mclg_on("rewards") else 1
        gems = mclg_on("soul_gems")
        for name in MCLG_REWARD_ENEMIES:
            enemy = getattr(store, name, None)
            if enemy is None or not isinstance(enemy.reward, list):
                continue
            key = "reward:" + name
            if key not in st:
                st[key] = list(enemy.reward)
            enemy.reward[:] = mclg_scale_reward(st[key], MCLG_SOUL_GEMS.get(name) if gems else None, mult)

    # ---- Glace ------------------------------------------------------------------------------

    def mclg_sync_glace():
        name, key, new = MCLG_GLACE
        enemy = getattr(store, name, None)
        if enemy is None or not isinstance(enemy.extra, dict):
            return
        st = mclg_records()
        rec = "glace:" + name
        if rec not in st:
            st[rec] = enemy.extra.get(key)
        value = new if mclg_on("glace") else st[rec]
        if value is None:
            enemy.extra.pop(key, None)
        else:
            enemy.extra[key] = value

    # ---- enemy lust -------------------------------------------------------------------------

    def mclg_move_extra(move):
        if isinstance(move, (tuple, list)) and len(move) > MCLG_MOVE_EXTRA and isinstance(move[MCLG_MOVE_EXTRA], dict):
            return move[MCLG_MOVE_EXTRA]
        return None

    def mclg_lust_slots():
        """[(record key, extras dict)] of every move that has the lust field."""
        out = []
        for name in mclg_enemy_names():
            moves = getattr(store, name).moves
            if not isinstance(moves, (list, tuple)):
                continue
            for idx, move in enumerate(moves):
                extra = mclg_move_extra(move)
                if extra is not None and MCLG_LUST_FIELD in extra:
                    out.append(("lust:%s#%d" % (name, idx), extra))
        return out

    def mclg_sync_lust():
        # The extras dicts are changed in place; enemies sharing a moves list (colour variants,
        # e_noxtar_B = e_noxtar_A.moves) share the dicts, which must be scaled only once.
        st = mclg_records()
        mult = MCLG_LUST_MULT if mclg_on("lust") else 1
        slots = mclg_lust_slots()
        original = {}
        for key, extra in slots:
            if key in st:
                original.setdefault(id(extra), st[key])
        for key, extra in slots:
            if key not in st:
                st[key] = original.setdefault(id(extra), extra[MCLG_LUST_FIELD])
            extra[MCLG_LUST_FIELD] = st[key] * mult

    # ---- treasure ---------------------------------------------------------------------------

    MCLG_CODE = {}

    def mclg_patch_int_const(func, old, new, expected):
        """Replace the int constant `old` by `new` in func's bytecode (nested code included)."""
        found = [0]

        def walk(code):
            consts = []
            for c in code.co_consts:
                if isinstance(c, types.CodeType):
                    c = walk(c)
                elif type(c) is int and c == old:
                    found[0] += 1
                    c = new
                consts.append(c)
            return code.replace(co_consts=tuple(consts))

        patched = walk(func.__code__)
        if found[0] != expected:
            mclg_log("%s: found constant %r %d times, expected %d; left unpatched" % (func.__name__, old, found[0], expected))
            return False
        func.__code__ = patched
        return True

    def mclg_prepare_treasure():
        for fname, old, new, n in MCLG_CONST_PATCHES:
            func = getattr(store, fname, None)
            if func is None:
                mclg_log("function %s not found; left unpatched" % fname)
                continue
            original = func.__code__
            if mclg_patch_int_const(func, old, new, n):
                MCLG_CODE[fname] = (original, func.__code__)

    def mclg_sync_treasure():
        on = mclg_on("treasure")
        for fname, (original, patched) in MCLG_CODE.items():
            getattr(store, fname).__code__ = patched if on else original

    mclg_prepare_treasure()

    # ---- everything -------------------------------------------------------------------------

    def mclg_sync_all():
        """Make the game match the switches. Safe to call at any time (it never throws)."""
        for fn in (mclg_sync_rewards, mclg_sync_glace, mclg_sync_lust, mclg_sync_treasure):
            try:
                fn()
            except Exception as e:
                mclg_log("%s failed: %s: %s" % (fn.__name__, type(e).__name__, e))

    def mclg_toggle(key):
        mclg_set(key, not mclg_on(key))
        mclg_sync_all()
        renpy.save_persistent()
        renpy.restart_interaction()

    def mclg_set_all(value):
        for key, _title, _desc in MCLG_FEATURES:
            mclg_set(key, value)
        mclg_sync_all()
        renpy.save_persistent()
        renpy.restart_interaction()

    config.after_load_callbacks.append(mclg_sync_all)

    # ---- the "MCLG mod" button in the game menu ---------------------------------------------

    def mclg_switch_label(key, title):
        return ("\u2611  " if mclg_on(key) else "\u2610  ") + title

    def mclg_menu_bg(alpha=1.0):
        try:
            return dark_color(ColorMain2b, alpha)
        except Exception:
            return "#1c2438"

    def mclg_interact():
        # Called before every interaction. Right-click opens the game menu; when one of its
        # screens is showing, add the button (it lives in the menu's own context, so it is
        # gone when the menu closes).
        if renpy.get_screen("mclg_menu_button") is None:
            for name in MCLG_MENU_SCREENS:
                if renpy.get_screen(name) is not None:
                    renpy.show_screen("mclg_menu_button")
                    break

    config.interact_callbacks.append(mclg_interact)

    # ---- about screen -----------------------------------------------------------------------

    def mclg_patch_about():
        # The game resets gui.* whenever the language changes (and at the start of a new game), so
        # this is also called from the translate blocks below.
        if MCLG_ABOUT_INSERT in gui.about:
            return
        if MCLG_ABOUT_ANCHOR in gui.about:
            gui.about = gui.about.replace(MCLG_ABOUT_ANCHOR, MCLG_ABOUT_INSERT + MCLG_ABOUT_ANCHOR, 1)
        else:
            mclg_log("about text anchor not found; credit line not added")

    mclg_patch_about()

    # ---- daily reset: the extra outfits -----------------------------------------------------

    def mclg_reset_day_items():
        if not mclg_on("outfits"):
            return
        for guard, ops in MCLG_RESET_DAY:
            if item_exists(getattr(store, guard)):
                for op, name in ops:
                    if op == "add":
                        inventory_add(inventory, getattr(store, name))
                    else:
                        inventory_rem(inventory, getattr(store, name))

    # Wrap three game labels. The wrapper calls the real label (override removed meanwhile).
    config.label_overrides.update({
        "initialize_variables_enemies": "mclg_initialize_variables_enemies",
        "initialize_variables_clothes": "mclg_initialize_variables_clothes",
        "reset_day": "mclg_reset_day",
    })

# What the mod changed in this save (see mclg_state), and the switches (all on by default).
default mclg_state = {}
default persistent.mclg_flags = {}

# Re-apply the about text after a language change (the game rebuilds gui.* then).
translate None python:
    mclg_patch_about()

translate english python:
    mclg_patch_about()

translate czech python:
    mclg_patch_about()

translate french python:
    mclg_patch_about()

translate german python:
    mclg_patch_about()

translate greek python:
    mclg_patch_about()

translate polish python:
    mclg_patch_about()

translate portuguese_br python:
    mclg_patch_about()

translate russian python:
    mclg_patch_about()

translate spanish python:
    mclg_patch_about()

label mclg_initialize_variables_enemies(init_enemy_list=[]):
    $ config.label_overrides.pop("initialize_variables_enemies", None)
    call initialize_variables_enemies(init_enemy_list)
    $ config.label_overrides["initialize_variables_enemies"] = "mclg_initialize_variables_enemies"
    $ mclg_forget(init_enemy_list)
    $ mclg_sync_all()
    return

label mclg_reset_day:
    $ mclg_reset_day_items()
    $ config.label_overrides.pop("reset_day", None)
    call reset_day
    $ config.label_overrides["reset_day"] = "mclg_reset_day"
    return

label mclg_initialize_variables_clothes:
    $ config.label_overrides.pop("initialize_variables_clothes", None)
    call initialize_variables_clothes
    $ config.label_overrides["initialize_variables_clothes"] = "mclg_initialize_variables_clothes"
    python:
        try: i_hackbra
        except NameError:
            i_hackbra = Item(name="Bra (only)", type="Equipment", image=Image("ICON/attire_bra.png", bilinear=False) )
            if not all_items.in_list(i_hackbra):
                all_items.add(i_hackbra)
        i_hackbra.order = 3500
        i_hackbra.properties = ["equipable","haswideshadow","unique",]
        i_hackbra.rarity = 6
        i_hackbra.cost = 25
        i_hackbra.equip_extra = {"name":"hackbra","equip_area":["top|1","top|0"],"stripable":True,"molestable":True}
        i_hackbra.set_desc('A normal bra, now outerwear.')

        try: i_demonicbraonly
        except NameError:
            i_demonicbraonly = Item(name="Demonic Bra (only)", type="Equipment", image=Image("ICON/attire_demonicbra.png", bilinear=False) )
            if not all_items.in_list(i_demonicbraonly):
                all_items.add(i_demonicbraonly)
        i_demonicbraonly.order = 3501
        i_demonicbraonly.properties = ["equipable","haswideshadow","unique"]
        i_demonicbraonly.rarity = 6
        i_demonicbraonly.cost = 250
        i_demonicbraonly.extra = {"extra_cost":[(i_darkorb,1),(i_alchemite_2,5)]}
        i_demonicbraonly.equip_extra = {"name":"demonicbraonly","equip_area":["top|1","top|0"],"stripable":True,"molestable":True}
        i_demonicbraonly.equip_attribure_dict = {a_allure:10, a_willpower:-15, a_luck:10} #for whatever reason, the luck I add is halved in-game
        i_demonicbraonly.set_desc('A bra shown to be worn by a demoness.')

        try: i_topless
        except NameError:
            i_topless = Item(name="Topless", type="Equipment", image=Image("ICON/magic_charm.png", bilinear=False) )
            if not all_items.in_list(i_topless):
                all_items.add(i_topless)
        i_topless.order = 3507
        i_topless.properties = ["equipable","haswideshadow","unique",]
        i_topless.rarity = 6
        i_topless.cost = 25
        i_topless.equip_extra = {"name":"topless","equip_area":["top|1","top|0"],"stripable":True,"molestable":True}
        i_topless.equip_attribure_dict = {a_willpower:10}
        i_topless.set_desc('You don\'t need proud clothes when you have a proud body underneath.')

        try: i_braless
        except NameError:
            i_braless = Item(name="Braless", type="Equipment", image=Image("ICON/magic_bubbleblast.png", bilinear=False) )
            if not all_items.in_list(i_braless):
                all_items.add(i_braless)
        i_braless.order = 3502
        i_braless.properties = ["equipable","haswideshadow","unique",]
        i_braless.rarity = 1
        i_braless.equip_extra = {"name":"braless","equip_area":["top|0"],"stripable":True,"molestable":False}
        i_braless.equip_attribure_dict = {a_cooldown:20, a_allure:5, a_speed:-10}
        i_braless.set_desc('Feels quite liberating')

        try: i_pantiesonly
        except NameError:
            i_pantiesonly = Item(name="Panties (only)", type="Equipment", image=Image("ICON/attire_panties.png", bilinear=False) )
            if not all_items.in_list(i_pantiesonly):
                all_items.add(i_pantiesonly)
        i_pantiesonly.order = 3550
        i_pantiesonly.properties = ["equipable","haswideshadow","unique","pantypull"]
        i_pantiesonly.rarity = 1
        i_pantiesonly.equip_extra = {"name":"pantiesonly","equip_area":["bottom|1","bottom|0"],"stripable":True,"molestable":True}
        i_pantiesonly.set_desc('A normal pair of panties, now outerwear.')

        try: i_demonicpantiesonly
        except NameError:
            i_demonicpantiesonly = Item(name="Demonic Panties", type="Equipment", image=Image("ICON/attire_demonicpanties.png", bilinear=False) )
            if not all_items.in_list(i_demonicpantiesonly):
                all_items.add(i_demonicpantiesonly)
        i_demonicpantiesonly.order = 3551
        i_demonicpantiesonly.properties = ["equipable","haswideshadow","unique","pantypull"]
        i_demonicpantiesonly.rarity = 6
        i_demonicpantiesonly.cost = 250
        i_demonicpantiesonly.extra = {"extra_cost":[(i_darkorb,1),(i_alchemite_2,5)]}
        i_demonicpantiesonly.equip_extra = {"name":"demonicpantiesonly","equip_area":["bottom|1","bottom|0"],"stripable":True,"molestable":True}
        i_demonicpantiesonly.equip_attribure_dict = {a_allure:10, a_willpower:-15, a_speed:10} #for whatever reason, the speed I add is halved in-game
        i_demonicpantiesonly.set_desc('A pair of panties shown to be worn by a demoness.')

        try: i_commando
        except NameError:
            i_commando = Item(name="Commando", type="Equipment", image=Image("ICON/magic_icerain.png", bilinear=False) )
            if not all_items.in_list(i_commando):
                all_items.add(i_commando)
        i_commando.order = 3552
        i_commando.properties = ["equipable","haswideshadow","unique","pantypull"]
        i_commando.rarity = 6
        i_commando.cost = 250
        i_commando.equip_extra = {"name":"commando","equip_area":["bottom|0"],"stripable":True,"molestable":False}
        i_commando.equip_attribure_dict = {a_arcane:20, a_willpower:15}
        i_commando.set_desc('I\'m ready to opperate in a small team behind enemy lines')

        try: i_bottomless
        except NameError:
            i_bottomless = Item(name="Bottomless", type="Equipment", image=Image("ICON/magic_charm.png", bilinear=False) )
            if not all_items.in_list(i_bottomless):
                all_items.add(i_bottomless)
        i_bottomless.order = 3557
        i_bottomless.properties = ["equipable","haswideshadow","unique","pantypull"]
        i_bottomless.rarity = 1
        i_bottomless.equip_extra = {"name":"bottomless","equip_area":["bottom|1","bottom|0"],"stripable":True,"molestable":True}
        i_bottomless.equip_attribure_dict = {a_speed: 20}
        i_bottomless.set_desc('Such freedom.')

        try: i_nude
        except NameError:
            i_nude = Item(name="Nude", type="Equipment", image=Image("ICON/magic_charm.png", bilinear=False) )
            if not all_items.in_list(i_nude):
                all_items.add(i_nude)
        i_nude.order = 3955
        i_nude.properties = ["equipable","hasshadow","unique",]
        i_nude.rarity = 1
        i_nude.equip_extra = {"name":"nude","equip_area":["bottom|0","bottom|1","top|0","top|1","sleeves|1", "feet|1"],"stripable":True,"molestable":True}
        i_nude.equip_attribure_dict = {a_speed:20}
        i_nude.set_desc('You don\'t need proud clothes when you have a proud body underneath.')

        try: i_barefoot
        except NameError:
            i_barefoot = Item(name="Barefoot", type="Equipment", image=Image("ICON/magic_charm.png", bilinear=False) )
            if not all_items.in_list(i_barefoot):
                all_items.add(i_barefoot)
        i_barefoot.order = 3709
        i_barefoot.properties = ["equipable","haswideshadow","unique"]
        i_barefoot.rarity = 1
        i_barefoot.equip_extra = {"name":"barefoot","equip_area":["feet|1"],"stripable":True,"molestable":True}
        i_barefoot.equip_attribure_dict = {a_cooldown:10}
        i_barefoot.set_desc('Watch out for rocks.')

        try: i_speedster
        except NameError:
            i_speedster = Item(name="Speedster\'s Blessing", type="Equipment", image=Image("ICON/attire_steampunkgoggles.png", bilinear=False) )
            if not all_items.in_list(i_speedster):
                all_items.add(i_speedster)
        i_speedster.order = 3753
        i_speedster.properties = ["equipable","hasshadow","unique","toggleattire"]
        i_speedster.rarity = 6
        i_speedster.equip_extra = {"name":"speed","equip_area":["head|1"],"stripable":True,"molestable":True}
        i_speedster.equip_attribure_dict = {a_arcane:100, a_speed:100, a_luck:100, a_cooldown:100, a_willpower:100,"mp_regen10":"MP Regen",  "hp_regen10":"{color="+ColorHealth+"}HP{/color} {color="+ColorOK+"}Regen{/color}"}
        i_speedster.set_desc('I just want to reach new content')
    return

# ---- screens: the "MCLG mod" button and its page --------------------------------------------

screen mclg_menu_button():
    zorder 150
    textbutton _("MCLG mod"):
        style "navigation_button"
        action ShowMenu("mclg_menu")
        xalign 1.0
        yalign 0.0
        xoffset -20
        yoffset 20

screen mclg_menu():
    tag menu

    use game_menu(_("MCLG mod"), scroll="viewport"):
        frame xpadding 10 ypadding 10 background mclg_menu_bg():
            has vbox spacing 10 xfill True
            text _("Click a change to turn it on or off. It takes effect at once and is kept for every save.") xmaximum 700
            for key, title, desc in MCLG_FEATURES:
                frame xpadding 10 ypadding 10 background mclg_menu_bg(0.75):
                    has vbox xfill True
                    textbutton mclg_switch_label(key, title):
                        style_prefix "check"
                        action Function(mclg_toggle, key)
                        selected mclg_on(key)
                        text_color ("#ffffff" if mclg_on(key) else "#8c8c8c")
                    text desc size gui.text_size - 3 xoffset 40 xmaximum 640
            hbox spacing 20:
                style_prefix "navigation"
                textbutton _("All on") action Function(mclg_set_all, True)
                textbutton _("All off") action Function(mclg_set_all, False)

