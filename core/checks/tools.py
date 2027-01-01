# core/checks/tools.py - what each tool's check does. All files go in ctx.folder.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import json
import os
import subprocess
import sys
import tempfile

from core import clean_env, stats_overlay
from core.checks.runner import check, forbidden


def _eq(got, want, what=""):
    assert got == want, f"{what} got {got!r}, wanted {want!r}"


def _picture(path, size=(64, 48), color=(200, 30, 30)):
    from PIL import Image
    Image.new("RGB", size, color).save(path)
    return path


# -- files -------------------------------------------------------------------
@check("explorer", home=True)
def explorer(ctx):
    from core import explorer_core as x
    a = ctx.write("a.txt")
    sub = x.new_folder(ctx.folder, "sub")
    sub = sub if isinstance(sub, str) else ctx.path("sub")
    x.paste(a, sub)
    assert os.path.isfile(os.path.join(sub, "a.txt"))
    _eq([e[0] for e in x.listing(ctx.folder)[0]], ["sub", "a.txt"])
    x.rename(a, "b.txt")
    x.delete(ctx.path("b.txt"))
    assert not os.path.exists(ctx.path("b.txt"))


@check("file_sorter", home=True)
def file_sorter(ctx):
    from core import file_sorter_core as s
    path = ctx.write("in/note.txt")
    rule = {"name": "t", "enabled": True, "logic": "AND",
            "conditions": [{"field": "extension", "op": "is_one_of", "value": "txt"}],
            "actions": [{"type": "move", "dest": ctx.path("sorted")}]}
    plan = s.build_plan([path], [rule])
    _eq(len(plan), 1, "matches")
    s.apply_action(path, rule["actions"][0], 1, lambda *_: None)
    assert os.path.isfile(ctx.path("sorted", "note.txt")) and not os.path.exists(path)


@check("file_inspector")
def file_inspector(ctx):
    from core import file_inspect_core as f
    path = _picture(ctx.path("really_a_picture.txt.png"))
    assert f.inspect(path)
    sums = f.hash_file(path)
    assert sums and f.verify(list(sums.values())[0], sums)


@check("archive")
def archive(ctx):
    from core import archive_core as a
    ctx.write("a.txt", "hello")
    made, count = a.create([ctx.path("a.txt")], ctx.folder, "t")
    folder, written, skipped = a.extract(made, ctx.path("out"))
    _eq((count, written, skipped), (1, 1, []))
    assert os.path.isfile(os.path.join(folder, "a.txt"))


@check("converter")
def converter(ctx):
    from core import converter_core as c
    md = ctx.write("doc.md", "# Title\n\nSome *text*.\n")
    out = c.convert_file(md, ctx.folder, "html")
    assert "Title" in ctx.read(os.path.basename(out))
    png = _picture(ctx.path("p.png"))
    assert os.path.getsize(c.convert_file(png, ctx.folder, "jpg")) > 0


def _copy_probe(ctx):
    """One line saying which way of writing a file still has it afterwards."""
    import shutil
    import time
    folder = ctx.path("probe")
    os.makedirs(folder, exist_ok=True)
    src = ctx.write("probe/source.txt", "abc")

    def plain(dst):
        with open(dst, "w", encoding="utf-8") as f:
            f.write("abc")

    def renamed(dst):
        plain(dst + ".part")
        os.replace(dst + ".part", dst)

    from core import file_safety
    ways = [("srboli-copy", lambda d: file_safety.safe_copy(src, d)),
            ("write", plain), ("write+rename", renamed),
            ("copyfile", lambda d: shutil.copyfile(src, d)),
            ("copy2", lambda d: shutil.copy2(src, d)),
            ("copy2+rename", lambda d: (shutil.copy2(src, d + ".part"), os.replace(d + ".part", d)))]
    out, made = [], []
    for name, way in ways:
        dst = os.path.join(folder, name.replace("+", "_") + ".txt")
        try:
            way(dst)
            out.append(f"{name}={'ok' if os.path.exists(dst) else 'GONE'}")
            made.append((name, dst))
        except OSError as e:
            out.append(f"{name}=error {e.errno}")
    time.sleep(0.5)
    later = [name for name, dst in made if not os.path.exists(dst)]
    return ", ".join(out) + f"; missing 0.5s later: {later or 'none'}; listed: {sorted(os.listdir(folder))}"


@check("fast_transfer")
def fast_transfer(ctx):
    from core import transfer_core as t
    ctx.write("src/a.txt", "a")
    ctx.write("src/d/b.txt", "bb")
    pairs = t.collect_files_with_relpaths(ctx.path("src"))
    done = t.run_transfer(pairs, ctx.path("dst"), "copy", 2, settle=0)
    # name the real reason: a missing file alone says nothing (seen on a phone)
    _eq([(r[0], r[3]) for r in done if r[0] != "done"], [], "not copied")
    try:
        _eq(ctx.read("dst", "d", "b.txt"), "bb")
    except FileNotFoundError as e:
        said = [(r[0], os.path.relpath(r[2], ctx.folder) if r[2] else r[3]) for r in done]
        raise AssertionError(f"{len(pairs)} found; results {said}; probe: {_copy_probe(ctx)}") from e
    assert os.path.exists(ctx.path("src", "a.txt")), "copy removed the source"


@check("backup")
def backup(ctx):
    from core import backup_core as b
    ctx.write("src/a.txt", "one")
    os.makedirs(ctx.path("dst"))
    first = b.run_backup(ctx.path("src"), ctx.path("dst"), "full", verify=True)
    assert first.ok, first.failed
    ctx.write("src/b.txt", "two")
    second = b.run_backup(ctx.path("src"), ctx.path("dst"), "incr")
    _eq((second.ok, second.copied), (True, 1), "incremental")
    group = b.set_dir_for(ctx.path("dst"), ctx.path("src"))
    res = b.run_restore(group, second.name, ctx.path("back"))
    _eq((res.error, res.failed, res.skipped), ("", [], []), "restore")
    _eq((ctx.read("back", "a.txt"), ctx.read("back", "b.txt")), ("one", "two"))


@check("sync")
def sync(ctx):
    from core import sync_core as one, twoway_core as two
    ctx.write("a/keep.txt", "new")
    ctx.write("a/d/extra.txt", "x")
    ctx.write("b/keep.txt", "old!")
    ctx.write("b/gone.txt", "bye")
    a, b = ctx.path("a"), ctx.path("b")
    plan = one.make_plan(a, b)
    _eq((plan.new, plan.changed, plan.removed),
        (["d/extra.txt"], ["keep.txt"], ["gone.txt"]), "plan")
    res = one.run_sync(a, b)
    assert res.ok, res.failed
    _eq(ctx.read("b", "keep.txt"), "new")
    assert not os.path.exists(ctx.path("b", "gone.txt"))
    assert any("gone.txt" in files for _, _, files in os.walk(b)), \
        "the removed file was not kept aside"
    ctx.write("c/from_c.txt", "c")
    ctx.write("d/from_d.txt", "d")
    state = ctx.path("state.json")
    both = two.run_sync(ctx.path("c"), ctx.path("d"), state_path=state)
    assert both.ok
    assert os.path.exists(ctx.path("c", "from_d.txt")) and \
        os.path.exists(ctx.path("d", "from_c.txt"))


@check("folder_colors", home=True)
def folder_colors(ctx):
    from core import folder_icons_core as f
    png = f.make_color_icon("#ff0000", ctx.path("red.png"))
    os.makedirs(ctx.path("folder"))
    f.apply(ctx.path("folder"), png, platform="linux", runner=lambda *a, **k: None)
    f.reset(ctx.path("folder"), platform="linux", runner=lambda *a, **k: None)


@check("disk_space")
def disk_space(ctx):
    from core import disk_usage_core as d
    ctx.write("big.bin", "x" * 5000)
    ctx.write("d/small.txt", "y")
    assert d.report(d.scan(ctx.folder))


@check("cleanup", home=True)
def cleanup(ctx):
    from core import cleanup_core as c
    found = c.categories()      # inside the throw-away home
    assert found
    c.scan(found)


# -- images and media --------------------------------------------------------
@check("image_tools")
def image_tools(ctx):
    from core import image_tools_core as i
    png = _picture(ctx.path("p.png"))
    out, _before, _after, size = i.resize_file(png, ctx.path("out"), "percent", 50) \
        if "percent" in getattr(i, "RESIZE_MODES", ("percent",)) else \
        i.resize_file(png, ctx.path("out"), "scale", 50)
    _eq(size, (32, 24), "resized")
    assert os.path.isfile(out)


@check("drawing")
def drawing(ctx):
    from core import drawing_core as d
    art = d.Drawing((100, 80))
    art.begin(d.TOOLS[0], (0, 0, 0), 3, False, (5, 5))
    art.move((50, 50))
    art.end()
    assert not art.is_empty()
    art.undo()
    assert art.is_empty()
    art.redo()
    art.save(ctx.path("art.png"))
    assert os.path.getsize(ctx.path("art.png")) > 0


@check("precision_canvas")
def precision_canvas(ctx):
    from core import precision_canvas_core as p
    _eq(p.calc("2*(3+4)"), 14)
    _eq(round(p.dist((0, 0), (3, 4)), 3), 5)


@check("color_picker", home=True)
def color_picker(ctx):
    from core import color_core as c
    _eq(c.parse_color("#abc"), (170, 187, 204))
    _eq(c.to_hex((255, 0, 0)).lower(), "#ff0000")
    c.save_palette(c.add_to_palette([], (1, 2, 3)))
    assert c.load_palette()


@check("qr")
def qr(ctx):
    from core import qr_core as q
    q.to_png(q.make("srboli test"), ctx.path("qr.png"))
    assert os.path.getsize(ctx.path("qr.png")) > 0
    if q.can_scan():
        _eq(q.scan_image(ctx.path("qr.png"))[0], "srboli test", "read back")


@check("shape_gen")
def shape_gen(ctx):
    import random
    from screens import shape_generator_screen as s
    for mode in s.PALETTE_MODES:
        assert s._make_palette(0.3, mode, random.Random(1)), mode


@check("knowledge")
def knowledge(ctx):
    from core import knowledge_core as k
    from screens.knowledge_screen import _shipped_levels
    lib = k.Library(ctx.path("knowledge"))
    levels = lib.seed(_shipped_levels())
    assert levels and lib.search(levels, "lobby")
    packed = lib.export(levels, ctx.path("out"))
    _eq(len(lib.import_file(packed)["entries"]), len(levels["entries"]), "entries after import")


@check("video", home=True)
def video(ctx):
    from core import video_player_core as v
    for n in ("a.mp4", "b.mp4"):
        ctx.write(n)
    q = v.Queue()
    _eq(q.add([ctx.folder]), 2, "added")
    q.step(1)
    ok, why = q.rename("c")
    assert ok, why
    assert os.path.isfile(ctx.path("c.mp4"))
    q.delete()
    assert not os.path.exists(ctx.path("c.mp4"))


@check("music")
def music(ctx):
    from core import mini_player as m
    for n in ("1.mp3", "2.mp3"):
        ctx.write(n)
    _eq(os.path.basename(m.next_sibling(ctx.path("1.mp3"))), "2.mp3")


@check("video_dl")
def video_dl(ctx):
    from core import video_dl_core as v
    assert v.clean_url("https://example.com/watch?v=1")
    assert "-o" in " ".join(v.program_args("yt-dlp", "https://example.com/v",
                                           ctx.folder, v.DEFAULT_FORMAT))


@check("gallery", home=True)
def gallery(ctx):
    from core import gallery_session as g, safe_write as w
    a = _picture(ctx.path("a.png"))
    os.makedirs(ctx.path("kept"))
    w.move_keep_both(a, ctx.path("kept"))
    assert os.path.isfile(ctx.path("kept", "a.png"))
    g.load()


# -- writing -----------------------------------------------------------------
@check("text_editor")
def text_editor(ctx):
    from core import safe_write as w
    w.write_text_atomic(ctx.path("n.md"), "# hi\n")
    _eq(ctx.read("n.md"), "# hi\n")
    from screens import md_parse
    assert md_parse.parse_markdown(ctx.read("n.md"))


@check("full_editor", home=True)
def full_editor(ctx):
    from core import studio_core as s
    doc = s.Document()
    doc.checkpoint()
    doc.add(s.make("shape", x=0, y=0, w=10, h=10))
    _eq(len(doc.objects), 1, "added")
    doc.undo()
    _eq(len(doc.objects), 0, "after undo")


@check("text_workbench")
def text_workbench(ctx):
    from core import text_workbench_core as t
    op = "sort_az" if "sort_az" in t.LINE_OPS else next(iter(t.LINE_OPS))
    assert t.apply_lines(op, "b\na")
    assert t.extract("emails", "mail a@b.co now")[0] == ["a@b.co"]
    from core import encode_core, link_check, network_core
    _eq(encode_core.convert("base64", "hi"), "aGk=", "base64")
    assert link_check.check("http://a@10.0.0.1/")[1]
    assert network_core.my_addresses()


@check("compressor")
def compressor(ctx):
    from core import compress_core as c
    text = "same line\n" * 100
    for key, _name, _about in c.METHODS:
        c.compress(text, key)
    _eq(c.compress(text, "row"), "same line  ×100\n")


@check("script_mode")
def script_mode(ctx):
    from core import speech_core as s
    text = "One. Two. " * 100
    _eq(" ".join(s.chunks(text, 50)).split(), text.split())


@check("ai_chat", home=True)
def ai_chat(ctx):
    from core import ai_chat_core as a
    msgs = [{"role": "user", "content": "hi"}]
    a.save_state(True, msgs, None)
    assert a.load_state()
    assert a.window(msgs)


@check("clipboard", home=True)
def clipboard(ctx):
    from core import clipboard_history_core as c
    h = c.History()
    h.add("alpha")
    h.add("beta")
    _eq(len(h.search("alp")), 1)


@check("speech", home=True)
def speech(ctx):
    from core import speech_core as s, dictation_core as d
    argv, _ = s.command("espeak-ng", "hi", 1.0)
    assert argv
    _eq(d.has_model(ctx.folder), False)
    # speaking is never tried here: it would be heard
    if getattr(sys, "frozen", False):
        assert not d.engine_problem(), d.engine_problem()


# -- learning and math -------------------------------------------------------
@check("learn", home=True)
def learn(ctx):
    from core import demo_course, demo_map, learn_core as L
    for demo in (demo_course, demo_map):
        plan, warns = L.parse_plan(json.dumps(demo.COURSE))
        assert not warns, warns
        L.save_plan(plan)
        st = L.load_progress()
        ui, li = L.next_lesson(st, plan)
        L.record_lesson(st, plan["id"], ui, li, 1, 1)
        L.save_progress(st)
        assert L.lesson_done(L.load_progress(), plan["id"], ui, li)
        L.delete_plan(plan["id"])


@check("math_steps")
def math_steps(ctx):
    from core import math_steps_core as m
    _eq([float(r) for r in m.line_roots(m.parse_line("2x + 4 = 10"))], [3.0])


@check("plotter")
def plotter(ctx):
    from core import plot_analysis as p
    found = p.roots(lambda x: x * x - 4, -10, 10)
    _eq([round(x, 2) for x in found], [-2.0, 2.0])


@check("binary")
def binary(ctx):
    from screens import binary_screen as b
    for base in b.BASES:
        code = b.text_to_codes("Hi", base)
        code = code[0] if isinstance(code, tuple) else code
        back = b.codes_to_text(code, base)
        _eq(back[0] if isinstance(back, tuple) else back, "Hi", base)


@check("morse")
def morse(ctx):
    from screens import morse_screen as m
    _eq("".join(m.REVERSE[m.MORSE[c]] for c in "SOS"), "SOS")


# -- time --------------------------------------------------------------------
@check("loading_timer")
def loading_timer(ctx):
    from core import when_done_core as w
    ran = []
    for system in ("linux", "win32", "darwin"):
        for action in ("Shut down", "Sleep"):
            argv = w.power_command(action, system)
            assert argv and forbidden(argv), f"not blocked in tests: {argv}"
            assert w.run_action(action, system, runner=ran.append)
    _eq(len(ran), 6, "commands handed to the stand-in")
    watch = w.Monitor("process", quiet_secs=0)
    watch.update(0, True)
    for t in (1, 2, 3):
        watch.update(t, False)
    assert watch.done, "a finished task was not noticed"


@check("pomodoro", home=True)
def pomodoro(ctx):
    from core import pomodoro_core as p
    timer = p.Pomodoro()
    timer.start(0)
    events = timer.tick(timer.duration("work") + 1)
    assert any(e[0] == "work_done" for e in events), events


@check("reminders", home=True)
def reminders(ctx):
    from core import reminders_core as r
    item = r.new_reminder("test", due="2020-01-01T10:00")
    r.save_reminders([item])
    _eq(len(r.load_reminders()), 1)
    assert r.scan_due(r.load_reminders(), r.load_state()), "nothing came due"


@check("basic_tools")
def basic_tools(ctx):
    from core import calc_core as c
    calc = c.Calc()
    calc.digit("6")
    calc.op("*")
    calc.digit("7")
    calc.equals()
    _eq(c.fmt(c.safe_eval("6*7")), "42")


# -- system ------------------------------------------------------------------
@check("system_stats")
def system_stats(ctx):
    try:
        import psutil
    except ImportError:
        from core import psutil_lite as psutil
    assert psutil.virtual_memory().total > 0
    _overlay_starts()


def _overlay_starts():
    """The Overlay tab's button: that process must still be there after a few seconds."""
    if "ANDROID_ARGUMENT" in os.environ or (sys.platform.startswith("linux") and not
            (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))):
        return
    command = stats_overlay.command()
    env = clean_env.env_for(command)            # started as the app starts it
    env.pop("KIVY_NO_ARGS", None)               # the test run sets it, a user's start has none
    with tempfile.TemporaryFile() as log:
        overlay = subprocess.Popen(command, env=env, stdout=log, stderr=subprocess.STDOUT)
        try:
            overlay.wait(timeout=6)
        except subprocess.TimeoutExpired:
            return
        finally:
            overlay.kill()
            overlay.wait()
        log.seek(0)
        raise AssertionError("the overlay window closed at once: "
                             + log.read().decode("utf-8", "replace")[-200:])


@check("startup", home=True)
def startup(ctx):
    from core import startup_core as s
    text = "[Desktop Entry]\nName=x\nExec=true\n"
    off = s.set_desktop_flags(text, True)
    assert s.desktop_disabled(s.parse_desktop(off))
    assert not s.desktop_disabled(s.parse_desktop(s.set_desktop_flags(off, False)))


@check("quickswitcher", home=True)
def quickswitcher(ctx):
    from core import launch_target as t
    assert t.tool_choices()
    t.write_request(ctx.folder, "chess")
    assert t.take_request(ctx.folder)


@check("cover", home=True)
def cover(ctx):
    from core import cover_core as c
    assert c.normalize_config(c.default_config())["boxes"] is not None


@check("cursor_overlay", home=True)
def cursor_overlay(ctx):
    from core import cursor_core as c
    assert c.canvas_size(c.clean({})) > 0


@check("hardware_test")
def hardware_test(ctx):
    from core import hardware_core as h
    keys = h.Keys()
    for name in ("a", "s", "a", "d"):
        keys.down(name)
    keys.up("s")
    assert keys.held == ["a", "d"] and keys.most == 3 and keys.seen == ["a", "s", "d"]


@check("calm_games")
def calm_games(ctx):
    import random
    from core import calm_core as c
    assert c.Sand(rng=random.Random(3)).solvable()
    w = c.Wipe(cols=4, rows=4)
    for _ in range(2):
        w.rub(2, 2, radius=4)
    assert w.clean() == 1
    from core import pipes_core as p
    assert not p.Turn(1, rng=random.Random(1)).solved
    j = p.Join(1, rng=random.Random(1))
    for path in j.answer:
        j.start(path[0])
        for cell in path[1:]:
            j.extend(cell)
    assert j.solved


@check("shortcut", home=True)
def shortcut(ctx):
    from core import desktop_entry as d
    if not d.is_supported():
        ctx.skip("shortcuts are a Linux feature")
    name = "Srboli test entry"
    errors, _ = d.validate(name, [sys.executable])
    assert not errors, errors
    filename = d.filename_for(name)
    _paths, error = d.install(d.build_entry(name, [sys.executable]), filename)
    assert not error, error
    ok, why = d.delete(filename)
    assert ok, why


@check("script_builder", home=True)
def script_builder(ctx):
    from core import script_builder_core as s
    action = next(iter(s.ACTIONS))
    assert s.generate([s.new_step(action)], "Bash")


# -- games and fun -----------------------------------------------------------
@check("chess")
def chess(ctx):
    import random
    from core import chess_core as c
    board = c.Position()
    _eq(len(board.legal_moves()), 20, "first moves")
    board = board.play(c.best_move(board, depth=1, rng=random.Random(1))) or board
    assert board.status() is not None or board.legal_moves()


@check("sticker")
def sticker(ctx):
    from PIL import Image, ImageDraw
    from core import sticker_core as s
    pic = Image.new("RGB", (80, 60), (0, 255, 0))
    ImageDraw.Draw(pic).rectangle((20, 15, 60, 45), fill=(200, 30, 30))
    pic.save(ctx.path("on_green.png"))
    frames, times = s.load_frames(ctx.path("on_green.png"))
    cut = s.cut_out(frames, "green")
    _eq((cut[0].getpixel((2, 2))[3], cut[0].getpixel((40, 30))[3]), (0, 255), "green screen")
    out, _ = s.save(cut, times, ctx.path("out"), "made", "gif")
    assert os.path.getsize(out) > 0


@check("gif_gallery")
def gif_gallery(ctx):
    from PIL import Image
    from core import gif_gallery_core as g
    Image.new("RGB", (8, 8), (200, 30, 30)).save(ctx.path("hi.gif"))
    lib = g.Library(ctx.path("library"))
    _eq(lib.add([ctx.path("hi.gif")])[0], 1, "added")
    made = lib.flood(lib.items(), ctx.path("pictures", g.FLOOD_NAME))
    assert os.path.isfile(made[0])
    lib.cleanup()
    assert not os.path.exists(made[0]) and os.path.isfile(lib.path(lib.entries[0]))


@check("combine")
def combine(ctx):
    from core import combine_core
    texts = [ctx.write("one.txt", "1"), ctx.write("two.txt", "2")]
    out, _ = combine_core.combine(texts, ctx.path("out"))
    with open(out, encoding="utf-8") as f:
        _eq(f.read(), "===== one.txt =====\n1\n\n===== two.txt =====\n2\n", "joined text")
    pictures = [_picture(ctx.path("a.png")), _picture(ctx.path("b.png"), color=(30, 200, 30))]
    out, _ = combine_core.combine(pictures, ctx.path("out"), cols=2)
    assert os.path.getsize(out) > 0 and out.endswith(".jpg"), out


@check("picture_text")
def picture_text(ctx):
    from core import ocr_core
    _eq(ocr_core.tidy("Hello  \n\n\n\nworld\n\f"), "Hello\n\nworld", "tidied text")


@check("unhelpful_calc")
def unhelpful_calc(ctx):
    ctx.on_main(_unhelpful_calc)


def _unhelpful_calc():
    from screens import unhelpful_calc_screen as u
    screen = u.UnhelpfulCalcScreen(name="check")
    for key in "1+1":
        screen._press(key)
    _eq(screen.display.text, "1+1", "typed")
    screen._equals()
    screen._show_error(0)
    assert screen.display.text in u.FAKE_ERRORS, screen.display.text


@check("floating_button")
def floating_button(ctx):
    from core import calc_core, overlay_android
    _eq(calc_core.fmt(calc_core.safe_eval("2+3*4")), "14", "bubble calculator")
    text = "srboli\n+calc\napp|org.example.app|Example"
    _eq(overlay_android.encode_items(overlay_android.parse_items(text)), text, "bubble items")


@check("image_viewer", home=True)
def image_viewer(ctx):
    import os
    import tempfile
    from core import image_view_core as v
    with tempfile.TemporaryDirectory() as tmp:
        for name in ("p10.png", "p2.png", "note.txt"):
            open(os.path.join(tmp, name), "wb").close()
        names = [os.path.basename(p) for p in v.siblings(os.path.join(tmp, "p2.png"))]
        _eq(names, ["p2.png", "p10.png"], "pictures of the folder, in order")


@check("media_viewer", home=True)
def media_viewer(ctx):
    from core import media_view_core as m
    files = m.media(["a.jpg", "b.mp3", "notes.txt", "a.jpg"])
    _eq((files, m.mixed(files)), (["a.jpg", "b.mp3"], True), "pictures and sounds together")


@check("file_lock", home=True)
def file_lock(ctx):
    ctx.on_main(_file_lock)


def _file_lock():
    import os
    import tempfile
    from core import vault_core as v
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "note.txt")
        with open(path, "wb") as f:
            f.write(b"secret")
        locked = v.encrypt_file(path, "password1")
        with open(v.decrypt_file(locked, "password1"), "rb") as f:
            _eq(f.read(), b"secret", "opened again")


@check("vault", home=True)
def vault(ctx):
    ctx.on_main(_vault)         # Java is only asked from the main thread here


def _vault():
    import tempfile
    from core import vault_core as v
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "a.txt")
        with open(src, "w") as f:
            f.write("secret")
        _eq(open(v.decrypt_file(v.encrypt_file(src, "password1"), "password1")).read(), "secret",
            "one file locked and opened")
        made, recovery = v.Vault.create(os.path.join(tmp, "vault"), "password1")
        fid = made.add(src)["id"]
        again = v.Vault.unlock_recovery(made.folder, recovery)
        _eq(again.read(fid), b"secret", "read back from the vault")


@check("untangle")
def untangle(ctx):
    import math
    import random
    from core import untangle_core as u
    start = u.new_game(12, random.Random(1))
    assert u.crossings(start)[1] > 0, "a new game is already solved"
    ring = [(0.5 + 0.4 * math.cos(i / 12 * 2 * math.pi), 0.5 + 0.4 * math.sin(i / 12 * 2 * math.pi))
            for i in range(12)]
    _eq((u.crossings(ring)[1], u.roundness(ring)), (0, 100), "a ring")


@check("last_card")
def last_card(ctx):
    import random
    from core import lastcard_core as c
    g = c.Game(3, random.Random(1))
    g.draw()
    g.pass_turn()
    for _ in range(3):
        g.bot_move()
    assert len(g.hands[0]) >= 8, "the drawn card was lost"     # a bot may add more


@check("word_games")
def word_games(ctx):
    import random
    from core import words_core as w
    _eq(w.score("lolly", "hello"), [0, 1, 2, 2, 0])
    assert w.Letters(random.Random(1)).targets and w.is_word("cat"), "the word lists"


@check("sudoku")
def sudoku(ctx):
    import random
    from core import sudoku_core as s
    puzzle, solution = s.make("Easy", random.Random(1))
    _eq(s.solve(puzzle, 2), [solution], "one answer")


@check("board", home=True)
def board(ctx):
    from core import board_core as b
    store = b.Store(ctx.folder)
    made = store.new("mind")
    store.save()
    _eq(len(b.Store(ctx.folder).current.links), len(made.links))


@check("notebook", home=True)
def notebook(ctx):
    from core import notes_core as n
    store = n.Store(ctx.folder)
    store.new_note()["text"] = "hello"
    store.save_notes()
    _eq(n.note_name(n.Store(ctx.folder).notes[0]), "hello")


@check("calendar", home=True)
def calendar(ctx):
    from core import notes_core as n
    store = n.Store(ctx.folder)
    store.add_event("2026-12-31", "party")
    _eq(n.Store(ctx.folder).events["2026-12-31"], ["party"])


@check("minesweeper", home=True)
def minesweeper(ctx):
    from core import infinite_mines_core as m
    world = m.World(seed=1)
    world.start()
    world.toggle_flag(1000, 1000)
    world.dig(500, 500)


@check("random_tools")
def random_tools(ctx):
    import random
    from core import wheel_core as w
    _eq(round(sum(size for _start, size in w.spans([1, 2, 3]))), 360)
    assert w.pick([1, 2, 3], random.random()) in (0, 1, 2)
    from screens.randomizer import _password_strength
    assert _password_strength("aB3$aB3$aB3$")[0] > _password_strength("a")[0]


@check("draw_guess")
def draw_guess(ctx):
    from core import draw_guess_core as g
    word = g.pick_word()
    assert g.is_correct(word.upper(), word) and "_" in g.mask(word)


@check("device_share")
def device_share(ctx):
    from core import share_core as s
    (a, pa), (b, pb) = s.keypair(), s.keypair()
    _eq(s.x25519(a, pb), s.x25519(b, pa))
    _eq(s.safe_name("../../x.txt"), "x.txt")


@check("volumes")
def volumes(ctx):
    from core import volume_core as v
    big = ctx.write("in/big.txt", "0123456789" * 30000)
    ctx.write("in/small.txt", "hi")
    plan = v.make_plan([ctx.path("in")], limit=100_000)
    out = v.write(plan, ctx.folder, "normal", 100_000)
    joined, count = v.join(out, ctx.folder)
    _eq(count, 2, "files back")
    with open(os.path.join(joined, "big.txt"), "rb") as a, open(big, "rb") as b:
        assert a.read() == b.read()
