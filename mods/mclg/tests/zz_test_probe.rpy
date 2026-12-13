# Test probe (never shipped). Copied next to the mod by test_game.py.
# Boots the game straight into a new game, waits until the game has run its own variable set-up
# (the last label of initialize_variables), writes the real in-game values of every target in
# zz_test_targets.json to zz_test_result.json, then quits.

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

    def zz_probe_dump():
        base = config.basedir
        targets = _json.load(open(_os.path.join(base, "game", "zz_test_targets.json"), encoding="utf-8"))
        names = zz_probe_names()
        res = {}
        for t in targets["targets"]:
            if not t.get("game"):
                continue
            key = "%s:%s.%s" % (t["kind"], t["object"], t["attribute"])
            try:
                if t["kind"] == "reward":
                    res[key] = zz_probe_fmt(getattr(store, t["object"]).reward, names)
                elif t["kind"] == "new_item":
                    res[key] = zz_probe_fmt(getattr(getattr(store, t["object"]), t["attribute"]), names)
                elif t["kind"] == "const":
                    code = getattr(store, t["object"]).__code__
                    res[key] = "old=%d,new=%d" % (zz_probe_count(code, int(t["original"])), zz_probe_count(code, int(t["expected"])))
                elif t["kind"] == "about":
                    res[key] = t["expected"] in gui.about and gui.about.index(t["expected"]) < gui.about.index(t["anchor"])
            except Exception as e:
                res[key] = "<error %s: %s>" % (type(e).__name__, e)
        res["overrides"] = dict(config.label_overrides)
        _json.dump(res, open(_os.path.join(base, "zz_test_result.json"), "w", encoding="utf-8"), indent=1)

label zz_probe_splash:
    return

label main_menu:
    return

label zz_probe_end:
    $ config.label_overrides.pop("initialize_variables_animations_hair", None)
    call initialize_variables_animations_hair
    $ zz_probe_dump()
    $ renpy.quit()
    return
