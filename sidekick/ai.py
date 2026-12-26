"""Talk to whatever AI you use.

Three ways in, set in config.toml under [ai] (and optionally [ai.smart] for a stronger second model):

  provider = "openai"     any OpenAI-compatible API: OpenAI, Gemini, OpenRouter, Groq, Together, DeepSeek,
                          Mistral, and local servers (Ollama, LM Studio, llama.cpp, vLLM)
  provider = "anthropic"  Anthropic's Messages API (Claude)
  provider = "command"    any command-line AI: the prompt goes in on stdin, the answer comes out on stdout
                          (claude -p, codex exec -, gemini -p, ollama run <model>, llm, aichat ...)

Every answer is cached per run, so a run that dies halfway (rate limit, laptop closed) resumes where it left off.
"""
import json
import os
import shlex
import subprocess
import time
import urllib.error
import urllib.request

from .core import config, digest, extract_json, load, log, save


class AIError(RuntimeError):
    pass


class RateLimited(AIError):
    """Out of quota / rate limited. The run stops and resumes on the next scheduled tick."""


def _settings(role):
    ai = config().get("ai")
    if not ai:
        raise AIError("config.toml has no [ai] section")
    base = {k: v for k, v in ai.items() if not isinstance(v, dict)}
    if role == "smart" and isinstance(ai.get("smart"), dict):
        base.update(ai["smart"])
    return base


def _post(url, payload, headers, timeout):
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json", **headers})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")[:500]
        if e.code in (429, 529) or "quota" in body.lower() or "rate limit" in body.lower():
            raise RateLimited(f"{e.code}: {body}")
        raise AIError(f"HTTP {e.code} from {url}: {body}")
    except urllib.error.URLError as e:
        raise AIError(f"could not reach {url}: {e.reason}")


def _key(s):
    env = s.get("api_key_env")
    if not env:
        return ""
    key = os.environ.get(env, "")
    if not key:                          # saved by `python -m sidekick setup` in the system keychain
        try:
            import keyring
            key = keyring.get_password("internship-sidekick", env) or ""
        except Exception:
            key = ""
    if not key:
        raise AIError(f"no API key found: set the environment variable {env}, or run `python -m sidekick setup` to save it")
    return key


def _once(s, prompt, want_json):
    p, timeout = s.get("provider", "openai"), s.get("timeout_seconds", 300)
    if p == "openai":
        url = s.get("base_url", "https://api.openai.com/v1").rstrip("/") + "/chat/completions"
        headers = {"Authorization": f"Bearer {_key(s)}"} if s.get("api_key_env") else {}
        payload = {"model": s["model"], "messages": [{"role": "user", "content": prompt}], "temperature": s.get("temperature", 0.4)}
        if want_json and s.get("json_mode", True):
            payload["response_format"] = {"type": "json_object"}
        try:
            out = _post(url, payload, headers, timeout)
        except RateLimited:
            raise
        except AIError:
            if "response_format" not in payload:
                raise
            payload.pop("response_format")              # some servers do not support JSON mode
            out = _post(url, payload, headers, timeout)
        return out["choices"][0]["message"]["content"]
    if p == "anthropic":
        url = s.get("base_url", "https://api.anthropic.com").rstrip("/") + "/v1/messages"
        headers = {"x-api-key": _key(s), "anthropic-version": "2023-06-01"}
        payload = {"model": s["model"], "max_tokens": s.get("max_tokens", 4096), "messages": [{"role": "user", "content": prompt}]}
        out = _post(url, payload, headers, timeout)
        return "".join(b.get("text", "") for b in out.get("content", []))
    if p == "command":
        cmd = s.get("command")
        if not cmd:
            raise AIError('provider = "command" needs command = "..." (for example: command = "claude -p")')
        r = subprocess.run(shlex.split(cmd), input=prompt, capture_output=True, text=True, timeout=timeout)
        text = (r.stdout or "") + ("\n" + r.stderr if r.returncode else "")
        low = text.lower()
        if r.returncode and any(w in low for w in ("rate limit", "usage limit", "quota", "too many requests", "429")):
            raise RateLimited(text[-400:])
        if r.returncode:
            raise AIError(f"`{cmd}` exited with {r.returncode}: {text[-400:]}")
        return r.stdout
    raise AIError(f"unknown provider {p!r} (use openai, anthropic or command)")


def ask(prompt, role="fast", want_json=True, run=None, retries=2):
    """Ask the AI. role="fast" for many small jobs, role="smart" for ranking and writing.
    With want_json, returns parsed JSON (retrying once with a reminder if the reply was not JSON)."""
    s = _settings(role)
    key = digest(s.get("provider"), s.get("model"), s.get("command"), prompt, want_json)
    if run is not None and key in run["cache"]:
        return run["cache"][key]
    last = None
    for attempt in range(retries + 1):
        p = prompt if attempt == 0 or not want_json else prompt + "\n\nReply with ONLY valid JSON. No prose, no code fences."
        try:
            text = _once(s, p, want_json)
        except RateLimited:
            raise
        except (AIError, subprocess.TimeoutExpired, KeyError, IndexError) as e:
            last = e
            time.sleep(3 * (attempt + 1))
            continue
        out = extract_json(text) if want_json else (text or "").strip()
        if out is not None and out != "":
            if run is not None:
                run["cache"][key] = out
                save("run.json", run)
            return out
        last = AIError("the reply was not valid JSON")
    raise AIError(f"{s.get('provider')}/{s.get('model') or s.get('command')}: {last}")


def describe(role):
    s = _settings(role)
    return s.get("label") or s.get("model") or (s.get("command") or "").split()[0]


def start_run(kind):
    """Resume an unfinished run of this kind, or start a fresh one."""
    run = load("run.json", None)
    if run and run.get("kind") == kind and not run.get("done"):
        log(f"resuming the {kind} run from {run['started']} ({len(run['cache'])} answers already saved)")
        return run
    run = {"kind": kind, "started": time.strftime("%Y-%m-%d %H:%M"), "cache": {}, "done": False}
    save("run.json", run)
    return run


def finish_run(run):
    run["done"] = True
    run["cache"] = {}
    save("run.json", run)
