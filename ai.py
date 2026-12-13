#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Termux AI - an AI shell assistant that runs inside Termux on Android.

Type what you want in Darija, Arabic or English. The model writes the shell
command, you confirm it, it runs, you see the output.

Usage:
  ai                  start the assistant
  ai --yolo           run commands without asking first
  ai --key KEY        save an API key
  ai --model NAME     save a model name
  ai --check          test the key and the model
"""

import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request

CONFIG_DIR = os.path.expanduser("~/.config/termux-ai")
CONFIG_FILE = os.path.join(CONFIG_DIR, "config.json")
GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta"

SYSTEM_PROMPT = (
    "You are a shell assistant running inside Termux on Android, aarch64, no root. "
    "The user writes in Moroccan Darija, Arabic, or English. "
    "Answer with one JSON object and nothing else, with exactly two keys: "
    '"command", a shell command or short bash script that does what the user asked, and '
    '"explain", one short sentence in Moroccan Darija saying what it does. '
    "Assume bash and that standard Termux packages may or may not be installed; "
    "install a package yourself in the command when you need it. "
    "Keep the command as short as it can be while still working. "
    'If the request needs no command at all, use an empty string for "command" '
    'and say why in "explain".'
)

HELP = """\
Termux AI - AI shell assistant

  ai                 start the assistant
  ai --yolo          run commands without asking first
  ai --key KEY       save an API key
  ai --model NAME    save a model name
  ai --check         test the key and the model
  ai -c "..."        run one request and stop
  ai --help          this text

Config: %s
Key also reads from AI_API_KEY in the environment.
""" % CONFIG_FILE


def load_config():
    try:
        with open(CONFIG_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_config(cfg):
    os.makedirs(CONFIG_DIR, exist_ok=True)
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    os.chmod(CONFIG_FILE, 0o600)


def http_json(url, payload=None):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:300]
        raise RuntimeError("HTTP %s: %s" % (e.code, detail))
    except urllib.error.URLError as e:
        raise RuntimeError("network: %s" % (e.reason,))
    except ValueError:
        raise RuntimeError("the server did not return JSON")


def gemini_pick_model(key):
    """Ask the API which models exist and pick a sensible one."""
    data = http_json("%s/models?key=%s" % (GEMINI_BASE, key))
    usable = []
    for m in data.get("models", []):
        methods = m.get("supportedGenerationMethods") or []
        if "generateContent" not in methods:
            continue
        usable.append(m.get("name", "").split("/")[-1])
    if not usable:
        raise RuntimeError("no model on this key supports generateContent")
    for name in usable:
        if "flash" in name and "lite" not in name:
            return name
    for name in usable:
        if "flash" in name:
            return name
    return usable[0]


def gemini_ask(key, model, prompt):
    url = "%s/models/%s:generateContent?key=%s" % (GEMINI_BASE, model, key)
    body = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.2, "maxOutputTokens": 900},
    }
    data = http_json(url, body)
    try:
        parts = data["candidates"][0]["content"]["parts"]
        return "".join(p.get("text", "") for p in parts)
    except (KeyError, IndexError):
        blocked = (data.get("promptFeedback") or {}).get("blockReason")
        raise RuntimeError("empty answer from the model%s" % (
            " (blocked: %s)" % blocked if blocked else ""))


def build_prompt(question, history):
    lines = []
    for q, cmd, out in history[-3:]:
        lines.append("Earlier the user asked: %s" % q)
        lines.append("You answered with: %s" % cmd)
        lines.append("Output was: %s" % out[:600])
    lines.append("Now the user asks: %s" % question)
    return SYSTEM_PROMPT + "\n\n" + "\n".join(lines)


def parse_answer(text):
    """Pull command and explain out of whatever the model actually returned."""
    text = text.strip()
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        try:
            obj = json.loads(text[start:end + 1])
            cmd = obj.get("command")
            if isinstance(cmd, str):
                return cmd.strip(), str(obj.get("explain", "")).strip()
        except ValueError:
            pass
    fence = re.search(r"```(?:bash|sh|shell)?\s*\n(.*?)```", text, re.S)
    if fence:
        return fence.group(1).strip(), ""
    return text, ""


def run(command):
    shell = os.environ.get("SHELL") or "/bin/sh"
    try:
        p = subprocess.run(command, shell=True, executable=shell,
                           capture_output=True, text=True)
        out = (p.stdout or "") + (p.stderr or "")
        return out.strip(), p.returncode
    except Exception as e:
        return "could not run: %s" % e, 1


def main():
    args = sys.argv[1:]
    cfg = load_config()

    if "--help" in args or "-h" in args:
        print(HELP)
        return 0

    if "--key" in args:
        i = args.index("--key")
        if i + 1 >= len(args):
            print("give me the key after --key")
            return 1
        cfg["api_key"] = args[i + 1].strip()
        save_config(cfg)
        print("key saved to %s" % CONFIG_FILE)
        return 0

    if "--model" in args:
        i = args.index("--model")
        if i + 1 >= len(args):
            print("give me the model name after --model")
            return 1
        cfg["model"] = args[i + 1].strip()
        save_config(cfg)
        print("model saved: %s" % cfg["model"])
        return 0

    yolo = "--yolo" in args or bool(cfg.get("yolo"))

    key = os.environ.get("AI_API_KEY") or cfg.get("api_key") or ""
    if not key:
        print("no API key yet.")
        print("get a free one from https://aistudio.google.com/apikey then run:")
        print("  ai --key YOUR_KEY")
        return 1

    model = os.environ.get("AI_MODEL") or cfg.get("model") or ""

    if "--check" in args:
        try:
            if not model:
                model = gemini_pick_model(key)
                cfg["model"] = model
                save_config(cfg)
                print("model: %s" % model)
            answer = gemini_ask(key, model, "say hello in one short line")
            print("ok: %s" % answer.strip()[:120])
            return 0
        except RuntimeError as e:
            print("failed: %s" % e)
            return 1

    try:
        if not model:
            model = gemini_pick_model(key)
            cfg["model"] = model
            save_config(cfg)
            print("using model: %s" % model)
    except RuntimeError as e:
        print("could not reach the API: %s" % e)
        return 1

    if "-c" in args or "--cmd" in args:
        flag = "-c" if "-c" in args else "--cmd"
        i = args.index(flag)
        if i + 1 >= len(args):
            print("give me the request after %s" % flag)
            return 1
        question = args[i + 1]
        try:
            raw = gemini_ask(key, model, build_prompt(question, []))
        except RuntimeError as e:
            print("the model failed: %s" % e)
            return 1
        command, explain = parse_answer(raw)
        if explain:
            print(explain)
        if not command:
            return 0
        print(command)
        if not yolo:
            try:
                ok = input("run it? [y/N] ").strip().lower()
            except (EOFError, KeyboardInterrupt):
                print()
                return 0
            if ok not in ("y", "yes", "\u0646\u0639\u0645", "\u0627\u064a\u0647"):
                return 0
        out, code = run(command)
        print(out if out else "(no output)")
        return code

    if yolo:
        print("yolo mode: commands run without asking. Ctrl-C stops a command.")

    print("write what you want, or exit. --yolo is %s." % ("on" if yolo else "off"))
    history = []
    while True:
        try:
            question = input("\n\u203a ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if not question:
            continue
        if question.lower() in ("exit", "quit", "q", "\u062e\u0631\u0648\u062c"):
            return 0
        try:
            raw = gemini_ask(key, model, build_prompt(question, history))
        except RuntimeError as e:
            print("the model failed: %s" % e)
            continue
        command, explain = parse_answer(raw)
        if explain:
            print(explain)
        if not command:
            history.append((question, "", ""))
            continue
        print("\n%s" % command)
        if not yolo:
            try:
                ok = input("run it? [y/N] ").strip().lower()
            except (EOFError, KeyboardInterrupt):
                print()
                return 0
            if ok not in ("y", "yes", "\u0646\u0639\u0645", "\u0627\u064a\u0647"):
                history.append((question, command, "the user declined"))
                continue
        out, code = run(command)
        print(out if out else "(no output)")
        if code:
            print("[exit %s]" % code)
        history.append((question, command, out))


if __name__ == "__main__":
    sys.exit(main())
