import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
SUPABASE_URL = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "").strip()

print("Iniciando radar.py...")
print(
    "Config:",
    f"GEMINI_OK={bool(GEMINI_API_KEY)}",
    f"SUPABASE_URL={SUPABASE_URL}",
    f"SUPABASE_KEY_OK={bool(SUPABASE_KEY)}",
)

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
    modelos = ["gemini-3.8-flash"]
    body = {
        "contents": [{"parts": [{"text": PROMPT}]}],
        "generationConfig": {
            "temperature": 0.9,
            "responseMimeType": "application/json",
        },
    }
    data = None
    ultimo_erro = ""

    for modelo in modelos:
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"{modelo}:generateContent?key={GEMINI_API_KEY}"
        )
        for tentativa in range(1, 5):
            req = urllib.request.Request(
                url,
                data=json.dumps(body).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            try:
                print(f"Chamando Gemini ({modelo}), tentativa {tentativa}...")
                with urllib.request.urlopen(req, timeout=60) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                break
            except urllib.error.HTTPError as e:
                detalhe = e.read().decode("utf-8", errors="ignore")
                ultimo_erro = f"Erro na API do Gemini ({e.code}): {detalhe}"
                if e.code in (429, 500, 502, 503, 504) and tentativa < 4:
                    espera = 5 * (2 ** (tentativa - 1))
                    print(f"{modelo} indisponível ({e.code}). Nova tentativa em {espera}s...")
                    time.sleep(espera)
                    continue
                print(ultimo_erro)
                sys.exit(1)
            except (urllib.error.URLError, TimeoutError, OSError) as e:
                ultimo_erro = f"Erro de rede ao chamar Gemini: {e}"
                if tentativa < 4:
                    espera = 5 * (2 ** (tentativa - 1))
                    print(f"{ultimo_erro}. Nova tentativa em {espera}s...")
                    time.sleep(espera)
                    continue
                print(ultimo_erro)
                sys.exit(1)
        if data is not None:
            break

    if data is None:
        print(ultimo_erro or "Falha ao obter resposta do Gemini após tentativas.")
        sys.exit(1)

    texto = (
        data.get("candidates", [{}])[0]
        .get("content", {})
        .get("parts", [{}])[0]
        .get("text", "")
        .strip()
    )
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

    itens_validos = [x for x in itens[:5] if isinstance(x, dict)]
    print(f"Gemini retornou {len(itens_validos)} itens válidos.")
    return itens_validos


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
        print("Nenhum item válido para inserir no Supabase.")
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
        print(f"Enviando {len(payload)} itens para {url}...")
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            criados = json.loads(raw) if raw else []
            print(f"HTTP {resp.status} | Sucesso! {len(criados)} produtos inseridos.")
            if len(criados) == 0:
                print(
                    "ATENÇÃO: Supabase devolveu 0 linhas inseridas. "
                    "Verifique RLS / política de INSERT ou se SUPABASE_KEY é a chave correta."
                )
    except urllib.error.HTTPError as e:
        detalhe = e.read().decode("utf-8", errors="ignore")
        print(f"Erro ao gravar no Supabase ({e.code}): {detalhe}")
        sys.exit(1)
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        print(f"Erro de rede ao gravar no Supabase: {e}")
        sys.exit(1)


if __name__ == "__main__":
    produtos = chamar_gemini()
    salvar_no_supabase(produtos)
