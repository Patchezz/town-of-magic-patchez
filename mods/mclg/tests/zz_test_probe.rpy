# Test probe (never shipped). Copied next to the mod by test_game.py.
# Boots the game straight into a new game, waits until the game has run its own variable set-up
# (the last label of initialize_variables), writes the real in-game values of every target in
# zz_test_targets.json to zz_test_result.json, then runs the mod's switches through every
# scenario (all off, each one off, all on again), tries the outfits, the menu screens and a
# real save, and quits.

init 999 python:
    config.label_overrides["splashscreen"] = "zz_probe_splash"
    config.label_overrides["initialize_variables_animations_hair"] = "zz_probe_end"

    import json as _json
    import os as _os
    import types as _types

    def zz_probe_names():
        out = {}
        for k, v in list(vars(store).items()):
            if k[:2] in ("i_", "a_", "e_", "s_") and not isinstance(v, (str, int, float, bool)):
                out.setdefault(id(v), k)
        return out

    def zz_probe_fmt(v, names):
        if id(v) in names:
            return names[id(v)]
        if isinstance(v, list):
            return "[" + ", ".join(zz_probe_fmt(x, names) for x in v) + "]"
        if isinstance(v, tuple):
            return "(" + ", ".join(zz_probe_fmt(x, names) for x in v) + ("," if len(v) == 1 else "") + ")"
        if isinstance(v, dict):
            return "{" + ", ".join(zz_probe_fmt(k, names) + ": " + zz_probe_fmt(x, names) for k, x in v.items()) + "}"
        return repr(v)

    def zz_probe_count(code, n):
        c = 0
        for k in code.co_consts:
            if isinstance(k, _types.CodeType):
                c += zz_probe_count(k, n)
            elif type(k) is int and k == n:
                c += 1
        return c

    def zz_probe_lust(enemy, attack=None):
        """[(attack id, value repr)] of the enemy's moves that have the lust field."""
        out = []
        moves = enemy.moves if isinstance(enemy.moves, (list, tuple)) else []
        for m in moves:
            if isinstance(m, (tuple, list)) and len(m) > 15 and isinstance(m[15], dict) and "activearousalinc" in m[15]:
                if attack is None or m[2] == attack:
                    out.append((m[2], repr(m[15]["activearousalinc"])))
        return out

    def zz_probe_values(targets):
        names = zz_probe_names()
        res = {}
        for t in targets["targets"]:
            if not t.get("game"):
                continue
            key = "%s:%s.%s" % (t["kind"], t["object"], t["attribute"])
            try:
                if t["kind"] in ("reward", "reward_shared"):
                    res[key] = zz_probe_fmt(getattr(store, t["object"]).reward, names)
                elif t["kind"] == "new_item":
                    res[key] = zz_probe_fmt(getattr(getattr(store, t["object"]), t["attribute"]), names)
                elif t["kind"] == "const":
                    code = getattr(store, t["object"]).__code__
                    res[key] = "old=%d,new=%d" % (zz_probe_count(code, int(t["original"])), zz_probe_count(code, int(t["expected"])))
                elif t["kind"] == "about":
                    res[key] = t["expected"] in gui.about and gui.about.index(t["expected"]) < gui.about.index(t["anchor"])
                elif t["kind"] == "extra_value":
                    k = t["attribute"][len("extra["):-1]
                    res[key] = repr(getattr(store, t["object"]).extra.get(k))
                elif t["kind"] == "lust":
                    res[key] = ",".join(v for _a, v in zz_probe_lust(getattr(store, t["object"]), t["attribute"]))
            except Exception as e:
                res[key] = "<error %s: %s>" % (type(e).__name__, e)
        # every move of every enemy that has the lust field, wherever it came from
        runtime = []
        for k, v in sorted(vars(store).items()):
            if k.startswith("e_") and isinstance(v, Enemy):
                runtime += [[k, a, val] for a, val in zz_probe_lust(v)]
        res["lust_runtime"] = runtime
        return res

    def zz_probe_scenarios(targets):
        out = {}
        keys = [k for k, _t, _d in MCLG_FEATURES]
        plan = [("all_off", set(keys))] + [("off_" + k, {k}) for k in keys] + [("all_on", set())]
        for name, off in plan:
            for k in keys:
                mclg_set(k, k not in off)
            mclg_sync_all()
            out[name] = zz_probe_values(targets)
        # leave everything on, as a player's default
        for k in keys:
            mclg_set(k, True)
        mclg_sync_all()
        return out

    def zz_probe_outfits():
        """What the daily reset asks the game to do, with the switch on and off. The game's
        own inventory functions are replaced by recorders (they need a running battle UI)."""
        out = {}
        calls = []
        real = (store.inventory_add, store.inventory_rem, store.item_exists)
        store.inventory_add = lambda inv, item, total=1: calls.append(("add", item))
        store.inventory_rem = lambda inv, item, total=1: calls.append(("rem", item))
        store.item_exists = lambda item: True
        try:
            for label, on in (("off", False), ("on", True)):
                mclg_set("outfits", on)
                del calls[:]
                mclg_reset_day_items()
                out[label] = [(op, zz_probe_names().get(id(i), "?")) for op, i in calls]
        except Exception as e:
            out["error"] = "%s: %s" % (type(e).__name__, e)
        finally:
            store.inventory_add, store.inventory_rem, store.item_exists = real
        mclg_set("outfits", True)
        return out

    def zz_probe_dump():
        base = config.basedir
        targets = _json.load(open(_os.path.join(base, "game", "zz_test_targets.json"), encoding="utf-8"))
        res = zz_probe_values(targets)
        res["overrides"] = dict(config.label_overrides)
        res["state_keys"] = len(mclg_records())
        res["savedir"] = config.savedir
        _json.dump(res, open(_os.path.join(base, "zz_test_result.json"), "w", encoding="utf-8"), indent=1)
        # the rest goes in a second file so a crash in it cannot hide the first result
        more = {"features": [k for k, _t, _d in MCLG_FEATURES]}
        for label, fn in (
            ("scenarios", lambda: zz_probe_scenarios(targets)),
            ("outfits", zz_probe_outfits),
        ):
            try:
                more[label] = fn()
            except Exception as e:
                more[label] = {"error": "%s: %s" % (type(e).__name__, e)}
        _json.dump(more, open(_os.path.join(base, "zz_test_result2.json"), "w", encoding="utf-8"), indent=1)

    def zz_probe_screens():
        """Show the mod's screens and the game menu, so any error in them surfaces."""
        out = {}
        base = config.basedir
        try:
            renpy.show_screen("preferences")
            renpy.pause(0.3)
            out["button_after_preferences"] = renpy.get_screen("mclg_menu_button") is not None
            renpy.screenshot(_os.path.join(base, "zz_shot_menu.png"))
            # the same menu without the button: a picture diff finds the button's box
            config.interact_callbacks.remove(mclg_interact)
            renpy.hide_screen("mclg_menu_button")
            renpy.pause(0.3)
            renpy.screenshot(_os.path.join(base, "zz_shot_menu_plain.png"))
            config.interact_callbacks.append(mclg_interact)
            renpy.hide_screen("preferences")
            renpy.hide_screen("mclg_menu_button")
            renpy.show_screen("mclg_menu")
            renpy.pause(0.3)
            out["menu_shown"] = renpy.get_screen("mclg_menu") is not None
            out["button_after_menu"] = renpy.get_screen("mclg_menu_button") is not None
            renpy.screenshot(_os.path.join(base, "zz_test_screen.png"))
            mclg_toggle("lust")
            mclg_toggle("lust")
            renpy.pause(0.1)
            out["lust_after_toggles"] = mclg_on("lust")
            renpy.hide_screen("mclg_menu")
            renpy.hide_screen("mclg_menu_button")
        except Exception as e:
            out["error"] = "%s: %s" % (type(e).__name__, e)
        return out

    zz_menu_active = [False]
    zz_menu_stage = [0]
    zz_menu_log = {}

    def zz_menu_probe():
        """Runs before every interaction (after the mod's own callback). While the game menu
        that a right-click opens is up: check the button, press it, check its page."""
        if not zz_menu_active[0]:
            return
        n = zz_menu_stage[0]
        zz_menu_stage[0] += 1
        zz_menu_log.setdefault("trace", []).append(
            [n, getattr(renpy.context(), "_menu", None), [s for s in MCLG_MENU_SCREENS if renpy.get_screen(s) is not None]]
        )
        try:
            if n == 0:
                zz_menu_log["screens"] = [s for s in MCLG_MENU_SCREENS if renpy.get_screen(s) is not None]
                zz_menu_log["button_first"] = renpy.get_screen("mclg_menu_button") is not None
                renpy.run(ShowMenu("mclg_menu"))  # what pressing the button does
            elif n == 1:
                zz_menu_log["page_shown"] = renpy.get_screen("mclg_menu") is not None
                zz_menu_log["button_still"] = renpy.get_screen("mclg_menu_button") is not None
                renpy.jump_out_of_context("zz_menu_done")
            else:
                renpy.jump_out_of_context("zz_menu_done")
        except renpy.game.JumpOutException:
            raise
        except Exception as e:
            zz_menu_log["error"] = "%s: %s" % (type(e).__name__, e)
            renpy.jump_out_of_context("zz_menu_done")

    config.interact_callbacks.append(zz_menu_probe)

    def zz_probe_save():
        out = {"savedir": config.savedir}
        try:
            renpy.save("zzprobe", extra_info="probe")
            out["saved"] = renpy.can_load("zzprobe")
            out["state_keys"] = len(mclg_records())
        except Exception as e:
            out["error"] = "%s: %s" % (type(e).__name__, e)
        return out

    def zz_probe_force_on():
        """Two states a new game does not have: Liam possessed by Valen (his lewd moves exist
        then) and the mind flayer event done (Master Cyclopus gets a lewd move)."""
        flag_list.add("event_mindflayer", value="2_zz", num=2)
        store.zz_real_has_status = store.enemy_has_status
        def fake(in_enemy=None, status=None):
            if in_enemy is e_liam and status is s_possessionvalen:
                return True
            return store.zz_real_has_status(in_enemy, status)
        store.enemy_has_status = fake

    def zz_probe_force_off():
        store.enemy_has_status = store.zz_real_has_status
        flag_list.rem("event_mindflayer")

    def zz_probe_forced(label):
        return {n: zz_probe_lust(getattr(store, n)) for n in ("e_liam", "e_mastercyclopus")}

    def zz_probe_finish(extra):
        base = config.basedir
        path = _os.path.join(base, "zz_test_result2.json")
        more = _json.load(open(path, encoding="utf-8"))
        more.update(extra)
        _json.dump(more, open(path, "w", encoding="utf-8"), indent=1)

label zz_probe_splash:
    return

label main_menu:
    return

label zz_probe_end:
    $ config.label_overrides.pop("initialize_variables_animations_hair", None)
    call initialize_variables_animations_hair
    $ zz_probe_dump()
    $ zz_probe_force_on()
    call initialize_variables_enemies([e_mastercyclopus, e_liam])
    $ zz_forced = {"on": zz_probe_forced("on")}
    $ mclg_set("lust", False)
    $ mclg_sync_all()
    $ zz_forced["off"] = zz_probe_forced("off")
    $ mclg_set("lust", True)
    $ mclg_sync_all()
    $ zz_forced["on_again"] = zz_probe_forced("on_again")
    call initialize_variables_enemies([e_mastercyclopus, e_liam])
    $ zz_forced["reinit"] = zz_probe_forced("reinit")
    $ zz_probe_force_off()
    $ zz_probe_finish({"forced": zz_forced})
    $ zz_menu_active[0] = True
    $ renpy.call_in_new_context("_game_menu")
    $ zz_menu_log["never_opened"] = True
    jump zz_menu_done

label zz_menu_done:
    $ zz_menu_active[0] = False
    $ zz_probe_finish({"rightclick": dict(zz_menu_log)})
    $ zz_probe_finish({"screens": zz_probe_screens()})
    $ zz_probe_finish({"save": zz_probe_save()})
    $ renpy.quit()
    return
