"""Add or remove the Studio's one include line in an existing nginx site file, and render the location snippet.

  python3 nginx_attach.py find    SITE_DIR HOST                 -> prints the file that holds HOST's HTTPS server block
  python3 nginx_attach.py check   SITE_FILE HOST BASE           -> exit 0 if the include can go in safely (prints why not)
  python3 nginx_attach.py attach  SITE_FILE HOST INCLUDE OUT     -> writes SITE_FILE + the include block to OUT
  python3 nginx_attach.py detach  SITE_FILE OUT                  -> writes SITE_FILE without the include block to OUT
  python3 nginx_attach.py render  TEMPLATE OUT BASE WEBROOT API_PORT AGENT_PORT

The HTTPS port comes from NYANG_PUBLIC_PORT (443 when unset), e.g. 4433 for https://aimon.teamzsoft.com:4433/.

Only the text between "# nyang-studio BEGIN" and "# nyang-studio END" is ours. Nothing else in the file changes:
attach inserts those three lines just before the closing brace of the one HTTPS server block for HOST.
"""
import os
import re
import sys

BEGIN = "# nyang-studio BEGIN (냥's 작업실: 이 사이 줄만 작업실 것)"
END = "# nyang-studio END"
BASE_RE = re.compile(r"(/[a-z0-9][a-z0-9_-]*)+")
HOST_RE = re.compile(r"[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+")


def _strip(text: str) -> str:
    """Same length as text, with comments and quoted strings blanked, so braces inside them don't count."""
    out, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if c == "#":
            j = text.find("\n", i)
            j = n if j < 0 else j
            out.append(" " * (j - i)); i = j
        elif c in "'\"":
            j = i + 1
            while j < n and text[j] != c:
                j += 2 if text[j] == "\\" else 1
            j = min(j + 1, n)
            out.append(re.sub(r"[^\n]", " ", text[i:j])); i = j
        else:
            out.append(c); i += 1
    return "".join(out)


def blocks(text: str, keyword: str):
    """(start, open_brace, close_brace, depth) for every `keyword { ... }` block."""
    s = _strip(text)
    res, stack = [], []
    for m in re.finditer(r"[{}]", s):
        if m.group() == "{":
            head = s[:m.start()].rsplit(";", 1)[-1].rsplit("}", 1)[-1].rsplit("{", 1)[-1]
            stack.append((head.strip(), m.start(), len(stack)))
        else:
            if not stack:
                raise SystemExit("중괄호가 맞지 않아요")
            head, open_at, depth = stack.pop()
            if head.split() and head.split()[0] == keyword:
                res.append((open_at - len(head), open_at, m.start(), depth, head))
    if stack:
        raise SystemExit("중괄호가 맞지 않아요")
    return res


def https_server_blocks(text: str, host: str, port: int = 443):
    s = _strip(text)
    found = []
    for start, open_at, close_at, depth, _ in blocks(text, "server"):
        body = s[open_at + 1:close_at]
        own = re.sub(r"\{[^{}]*\}", "", body)
        while re.search(r"\{[^{}]*\}", own):
            own = re.sub(r"\{[^{}]*\}", "", own)
        names = [n for m in re.finditer(r"\bserver_name\s+([^;]+);", own) for n in m.group(1).split()]
        listens = re.findall(r"\blisten\s+([^;]+);", own)
        tls = any(re.match(rf"(\S*:)?{port}(\s|$)", l.strip()) and (port == 443 or " ssl" in f" {l}") for l in listens)
        if host in names and tls:
            found.append((open_at, close_at, body))
    return found


def check(text: str, host: str, base: str, port: int = 443) -> list:
    problems = []
    if BEGIN in text:
        problems.append("이미 작업실 include가 들어 있어요 (publish를 두 번 할 필요 없음)")
    servers = https_server_blocks(text, host, port)
    if len(servers) != 1:
        problems.append(f"{host}:{port}의 HTTPS server 블록이 {len(servers)}개예요 (딱 1개여야 해요)")
        return problems
    body = _strip(servers[0][2])
    for m in re.finditer(r"\blocation\s+(=|\^~|~\*?)?\s*([^\s{]+)", body):
        mod, path = m.group(1) or "", m.group(2)
        if not mod.startswith("~") and (path.rstrip("/") == base or path.startswith(base + "/")):
            problems.append(f"기존 location {path}가 작업실 경로와 겹쳐요")
        if mod.startswith("~") and "nyangstudio" in path:
            problems.append(f"기존 정규식 location {path}가 작업실 경로를 가리켜요")
    own = re.sub(r"\{[^{}]*\}", "", body)
    for kw in ("rewrite", "return"):
        if re.search(rf"(^|\s){kw}\s", own):
            problems.append(f"server 블록 바로 아래에 {kw}가 있어요 (모든 경로에 먼저 적용될 수 있어 확인이 필요해요)")
    return problems


def attach(text: str, host: str, include: str, port: int = 443) -> str:
    servers = https_server_blocks(text, host, port)
    if len(servers) != 1:
        raise SystemExit(f"{host}:{port}의 HTTPS server 블록이 {len(servers)}개예요")
    close_at = servers[0][1]
    line_start = text.rfind("\n", 0, close_at) + 1
    indent = "    "
    block = f"{indent}{BEGIN}\n{indent}include {include};\n{indent}{END}\n"
    if text[line_start:close_at].strip():      # "}" shares its line with other text
        return text[:close_at] + "\n" + block + text[close_at:]
    return text[:line_start] + block + text[line_start:]


def detach(text: str) -> str:
    return re.sub(r"[ \t]*" + re.escape(BEGIN) + r"\n.*?" + re.escape(END) + r"[ \t]*\n", "", text, flags=re.S)


def render(template: str, base: str, webroot: str, api: str, agent: str) -> str:
    if not BASE_RE.fullmatch(base):
        raise SystemExit("경로는 /nyangstudio 같은 모양이어야 해요: " + base)
    if not (api.isdigit() and agent.isdigit()) or not webroot.startswith("/"):
        raise SystemExit("포트·폴더 값이 이상해요")
    out = template.replace("@BASE@", base).replace("@WEBROOT@", webroot.rstrip("/"))
    return out.replace("@API_PORT@", api).replace("@AGENT_PORT@", agent)


def find(site_dir: str, host: str, port: int = 443) -> list:
    hits = []
    for name in sorted(os.listdir(site_dir)):
        p = os.path.join(site_dir, name)
        if os.path.isfile(p):
            try:
                if https_server_blocks(open(p, encoding="utf-8").read(), host, port):
                    hits.append(os.path.realpath(p))
            except (SystemExit, UnicodeDecodeError):
                continue
    return hits


def main(argv):
    port = int(os.environ.get("NYANG_PUBLIC_PORT") or 443)
    cmd = argv[1]
    if cmd == "find":
        hits = find(argv[2], argv[3], port)
        if len(hits) != 1:
            raise SystemExit(f"{argv[3]}:{port}의 HTTPS server 블록이 든 파일이 {len(hits)}개예요: {hits}")
        print(hits[0])
    elif cmd == "check":
        host, base = argv[3], argv[4]
        if not HOST_RE.fullmatch(host) or not BASE_RE.fullmatch(base):
            raise SystemExit("주소·경로 모양이 이상해요")
        problems = check(open(argv[2], encoding="utf-8").read(), host, base, port)
        for p in problems:
            print("  - " + p)
        sys.exit(1 if problems else 0)
    elif cmd == "attach":
        open(argv[5], "w", encoding="utf-8").write(attach(open(argv[2], encoding="utf-8").read(), argv[3], argv[4], port))
    elif cmd == "detach":
        open(argv[3], "w", encoding="utf-8").write(detach(open(argv[2], encoding="utf-8").read()))
    elif cmd == "render":
        tpl, out, base, webroot, api, agent = argv[2:8]
        open(out, "w", encoding="utf-8").write(render(open(tpl, encoding="utf-8").read(), base, webroot, api, agent))
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
