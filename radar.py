import json
import os
import re
import sys
import urllib.error
import urllib.request

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
SUPABASE_URL = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "").strip()

if not GEMINI_API_KEY or not SUPABASE_URL or not SUPABASE_KEY:
    print("Erro: faltam variáveis GEMINI_API_KEY, SUPABASE_URL ou SUPABASE_KEY.")
    sys.exit(1)

PROMPT = """
Gere exatamente 5 ideias de produtos com alto apelo visual e potencial de venda para vídeos curtos de afiliado na Shopee Brasil (9:16 vertical, 10 a 15 segundos, tela limpa SEM texto na tela, demonstração física simples).
Varie as categorias entre: Casa / Utilidades, Cozinha / Organização, Eletrônicos / Acessórios, Limpeza / Casa e Beleza / Cuidados.

Responda APENAS com um array JSON válido (sem texto antes ou depois, sem blocos markdown) neste formato exato:
[
  {
    "nome": "Nome curto e claro do produto",
    "categoria": "Categoria",
    "duracao": 12,
    "obs": "1) Gancho (0-2s): ...\n2) Demonstração: ...\n3) Fecho (12s): ..."
  }
]
Regras:
- "duracao" deve ser 10, 12 ou 15 (número inteiro).
- Em "obs", use sempre 3 linhas: 1) Gancho (0-2s), 2) Demonstração sem texto na tela, 3) Fecho curto convidando a conferir o link na descrição (9:16, 720p H.264).
"""


def chamar_gemini():
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"gemini-3.8-flash:generateContent?key={GEMINI_API_KEY}"
    )
    body = {
        "contents": [{"parts": [{"text": PROMPT}]}],
        "generationConfig": {
            "temperature": 0.9,
            "responseMimeType": "application/json",
        },
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detalhe = e.read().decode("utf-8", errors="ignore")
        print(f"Erro na API do Gemini ({e.code}): {detalhe}")
        sys.exit(1)

    texto = (
        data.get("candidates", [{}])[0]
        .get("content", {})
        .get("parts", [{}])[0]
        .get("text", "")
        .strip()
    )

    # Remove eventuais marcações ```json ... ```
    texto = re.sub(r"^```(?:json)?\s*", "", texto)
    texto = re.sub(r"\s*```$", "", texto).strip()

    try:
        itens = json.loads(texto)
    except json.JSONDecodeError as e:
        print("Falha ao interpretar JSON retornado pelo Gemini:", e)
        print("Texto bruto:", texto)
        sys.exit(1)

    if not isinstance(itens, list) or not itens:
        print("Resposta do Gemini não retornou uma lista válida.")
        sys.exit(1)

    return itens[:5]


def salvar_no_supabase(itens):
    payload = []
    for item in itens:
        nome = str(item.get("nome", "")).strip()
        if not nome:
            continue
        dur = item.get("duracao", 12)
        if dur not in (10, 12, 15):
            dur = 12
        payload.append(
            {
                "nome": nome,
                "categoria": str(item.get("categoria", "Geral")).strip() or "Geral",
                "duracao": dur,
                "link": "",
                "obs": str(item.get("obs", "")).strip(),
                "status": "Na Fila",
            }
        )

    if not payload:
        print("Nenhum item válido para inserir.")
        sys.exit(1)

    url = f"{SUPABASE_URL}/rest/v1/produtos"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "apikey": SUPABASE_KEY,
            "Authorization": f"Bearer {SUPABASE_KEY}",
            "Prefer": "return=representation",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            criados = json.loads(resp.read().decode("utf-8"))
            print(f"Sucesso! {len(criados)} produtos inseridos na tabela produtos.")
    except urllib.error.HTTPError as e:
        detalhe = e.read().decode("utf-8", errors="ignore")
        print(f"Erro ao gravar no Supabase ({e.code}): {detalhe}")
        sys.exit(1)


if __name__ == "__main__":
    produtos = chamar_gemini()
    salvar_no_supabase(produtos)
