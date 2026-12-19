"""Local operator roles and separately scoped receipt links. Never put keys in query strings."""

from __future__ import annotations

import argparse
import hashlib
import hmac
import secrets
import webbrowser
from dataclasses import dataclass
from functools import lru_cache

from .database import LOCAL
from .workflow import Problem, require

ROLES = {
    "owner": "本机负责人",
    "support": "技术支持",
    "engineer": "研发",
    "reviewer": "知识审核",
    "demo": "演示坐席",
}


@lru_cache(maxsize=1)
def secret():
    path = LOCAL / "access.key"
    if not path.exists():
        LOCAL.mkdir(parents=True, exist_ok=True)
        with path.open("x", encoding="ascii") as handle:
            handle.write(secrets.token_hex(32))
    return bytes.fromhex(path.read_text(encoding="ascii").strip())


def sign(scope):
    return hmac.new(secret(), scope.encode(), hashlib.sha256).hexdigest()


def staff_token(role):
    return role + "." + sign("staff:" + role)


def receipt(space, n):
    return f"{space}.{n}." + sign(f"customer:{space}:{n}")


@dataclass(frozen=True)
class Identity:
    space: str
    role: str

    @property
    def name(self):
        return ROLES[self.role]

    def check(self, *roles):
        require(self.role in ("owner", "demo", *roles), "当前身份没有此操作权限。", 403)

    @property
    def external(self):
        return self.role in ("owner", "support")


def identify(space, credential):
    if not credential and space == "demo":
        return Identity(space, "demo")
    role = credential.partition(".")[0]
    if role not in ROLES or role == "demo" or not secrets.compare_digest(credential, staff_token(role)):
        raise Problem("请用本机工作台入口打开此空间。", 401)
    return Identity(space, role)


def open_staff(role="owner", port=18940):
    link = f"http://127.0.0.1:{port}/#access=" + staff_token(role)
    webbrowser.open(link)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--role", choices=list(ROLES)[:-1], default="owner")
    parser.add_argument("--port", type=int, default=18940)
    args = parser.parse_args()
    open_staff(args.role, args.port)
