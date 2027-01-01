from ..domain.models import ProviderKind
from .antigravity import AntigravityAdapter
from .base import ProviderAdapter
from .claude_code import ClaudeCodeAdapter
from .codex import CodexAdapter
from .manual import DotsAdapter, MuseAdapter, PickleAdapter

ADAPTERS: dict[ProviderKind, ProviderAdapter] = {
    a.kind: a for a in (CodexAdapter(), ClaudeCodeAdapter(), AntigravityAdapter(),
                        MuseAdapter(), PickleAdapter(), DotsAdapter())
}


def get_adapter(kind: ProviderKind) -> ProviderAdapter:
    return ADAPTERS[kind]
