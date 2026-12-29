from __future__ import annotations

from urllib.parse import urlparse

from .models import Provider

# Each extractor receives (q, U, A): the query helper and user/assistant wrappers.
# Keeping the selector snippets here means adding a provider is one registry entry.
PROVIDERS: dict[str, Provider] = {
    "chatgpt": Provider(
        key="chatgpt",
        name="ChatGPT",
        color="#10a37f",
        hosts=("chatgpt.com", "chat.openai.com", "openai.com"),
        extractor_js="""(q, U, A) => q('[data-message-author-role]').map(e => ({
            role: e.getAttribute('data-message-author-role') === 'user' ? 'user' : 'assistant',
            el: e.querySelector('.markdown, .prose') || e,
        }))""",
    ),
    "claude": Provider(
        key="claude",
        name="Claude",
        color="#d97757",
        hosts=("claude.ai",),
        extractor_js="""(q, U, A) => [
            ...q('[data-testid="user-message"]').map(U),
            ...q('[data-testid="assistant-message"]').map(A),
        ]""",
    ),
    "gemini": Provider(
        key="gemini",
        name="Gemini",
        color="#4285f4",
        hosts=("gemini.google.com", "g.co", "bard.google.com"),
        extractor_js="""(q, U, A) => [
            ...q('user-query .query-text, user-query-content .query-text, .query-text').map(U),
            ...q('model-response message-content, model-response .markdown, .model-response-text').map(A),
        ]""",
    ),
    "grok": Provider(
        key="grok",
        name="Grok",
        color="#8a8a99",
        hosts=("grok.com", "x.com", "x.ai", "grok.x.ai"),
        extractor_js="""(q, U, A) => [
            ...q('.items-end .message-bubble').map(U),
            ...q('.response-content-markdown, .items-start .message-bubble').map(A),
        ]""",
    ),
    "deepseek": Provider(
        key="deepseek",
        name="DeepSeek",
        color="#4d6bfe",
        hosts=("deepseek.com",),
        extractor_js="""(q, U, A) => q('.ds-message').map(e => {
            const think = e.querySelector('.ds-think-content');
            const md = e.querySelector('.ds-markdown');
            if (think) return A(think.parentElement);
            if (md) return U(md);
            return U(e);
        })""",
    ),
    "qwen": Provider(
        key="qwen",
        name="Qwen",
        color="#7c5cff",
        hosts=("qwen.ai", "qwenlm.ai", "qianwen.com", "tongyi.aliyun.com"),
        extractor_js="""(q, U, A) => [
            ...q('[class*="user-message"], [class*="questionItem"], [class*="UserMessage"]').map(U),
            ...q('[class*="response-message-content"], .qwen-markdown, [class*="markdown-body"]').map(A),
        ]""",
    ),
    "mistral": Provider(
        key="mistral",
        name="Le Chat",
        color="#fa5310",
        hosts=("mistral.ai",),
        tui_chip=False,
    ),
    "perplexity": Provider(
        key="perplexity",
        name="Perplexity",
        color="#20b8cd",
        hosts=("perplexity.ai",),
        tui_chip=False,
    ),
    "copilot": Provider(
        key="copilot",
        name="Copilot",
        color="#2f9bff",
        hosts=("copilot.microsoft.com",),
        tui_chip=False,
    ),
    "kimi": Provider(
        key="kimi",
        name="Kimi",
        color="#2d6bff",
        hosts=("kimi.com", "kimi.moonshot.cn"),
        tui_chip=False,
    ),
    "poe": Provider(
        key="poe",
        name="Poe",
        color="#7b5cff",
        hosts=("poe.com",),
        tui_chip=False,
    ),
}

OTHER = Provider(key="other", name="AI Chat", color="#8b5cf6", hosts=(), tui_chip=True)


def detect_provider(url: str) -> str:
    host = (urlparse(url if "//" in url else "https://" + url).hostname or "").lower()
    for key, provider in PROVIDERS.items():
        if any(host == h or host.endswith("." + h) for h in provider.hosts):
            return key
    return "other"


def provider_meta(key: str) -> tuple[str, str]:
    provider = PROVIDERS.get(key, OTHER)
    return provider.name, provider.color


def get_provider(key: str) -> Provider:
    return PROVIDERS.get(key, OTHER)


def build_provider_spec_js() -> str:
    """Build the JS `spec` object from the registry."""
    parts = [
        f"{key}: {provider.extractor_js}"
        for key, provider in PROVIDERS.items()
        if provider.extractor_js
    ]
    return "{\n" + ",\n".join(parts) + "\n}"
