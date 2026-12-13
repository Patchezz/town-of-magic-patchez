# MCLG mod for Town of Magic 0.77.5, as a patch file.
#
# Original MCLG mod by Fantasmic. Ported to 0.77.5 as a patch file by Patchez.
# Drop this file (and the images/ folder) into the game's game/ folder. It contains none of the
# game's code: it changes values after the game has defined them, and wraps three labels with
# config.label_overrides. If a game update renames something the patch relies on, it logs a
# line starting with "MCLG:" to log.txt and leaves that part alone.

init 999 python:
    import types

    # ---- data: the changes, as tables (checked by mods/mclg/tests) ----------------------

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

    # ---- logic ----------------------------------------------------------------------------

    def mclg_log(msg):
        renpy.write_log("MCLG: " + msg)

    def mclg_scale_reward(reward, soul_gem=None):
        """Return the reward list with coin/xp/sp multiplied and the soul gem count replaced."""
        out = []
        for item, n in reward:
            if item in (i_coin, i_xp, i_sp):
                out.append((item, MCLG_REWARD_MULT * n))
            elif item is i_soul_gem and soul_gem is not None:
                out.append((item, soul_gem))
            else:
                out.append((item, n))
        return out

    def mclg_apply_enemy_rewards(init_enemy_list):
        # Mirrors the game: only enemies it just re-initialised get their rewards reset.
        for name in MCLG_REWARD_ENEMIES:
            enemy = getattr(store, name, None)
            if enemy is None:
                continue
            if len(init_enemy_list) == 0 or enemy in init_enemy_list:
                enemy.reward = mclg_scale_reward(enemy.reward, MCLG_SOUL_GEMS.get(name))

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

    for _fname, _old, _new, _n in MCLG_CONST_PATCHES:
        _f = getattr(store, _fname, None)
        if _f is None:
            mclg_log("function %s not found; left unpatched" % _fname)
        else:
            mclg_patch_int_const(_f, _old, _new, _n)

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

    def mclg_reset_day_items():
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
    $ mclg_apply_enemy_rewards(init_enemy_list)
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
