import json
import os
import random
import re
import sys
import time
import urllib.error
import urllib.request


def log(msg):
    print(msg, flush=True)


GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
SUPABASE_URL = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "").strip()

PROMPT = """
Gere exatamente 5 ideias de produtos físicos para vídeos curtos de afiliado na Shopee Brasil.
Formato de vídeo: 9:16 vertical, 10 a 15 segundos, 720p H.264, tela LIMPA (sem texto, legendas ou selos na imagem).
Varie as categorias entre Casa, Cozinha, Organização, Limpeza e Cuidados, evitando repetir caixas de som Bluetooth genéricas.

Responda APENAS com um array JSON válido (sem markdown):
[
  {
    "nome": "Nome curto do produto",
    "categoria": "Categoria",
    "duracao": 12,
    "obs": "1) Gancho (0-2s): ...\n2) Demonstração: ...\n3) Fecho: ..."
  }
]
"""


def chamar_gemini():
    modelos = ["gemini-3.8-flash"]
    body = {
        "contents": [{"parts": [{"text": PROMPT}]}],
        "generationConfig": {
            "temperature": 0.8,
            "responseMimeType": "application/json",
        },
    }
    data = None
    ultimo_erro = ""
    max_tentativas = 8

    for modelo in modelos:
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"{modelo}:generateContent?key={GEMINI_API_KEY}"
        )
        for tentativa in range(1, max_tentativas + 1):
            req = urllib.request.Request(
                url,
                data=json.dumps(body).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            try:
                log(f"Chamando Gemini ({modelo}), tentativa {tentativa}/{max_tentativas}...")
                with urllib.request.urlopen(req, timeout=60) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                break
            except urllib.error.HTTPError as e:
                detalhe = e.read().decode("utf-8", errors="ignore")
                ultimo_erro = f"Erro na API do Gemini ({e.code}): {detalhe}"
                if e.code in (429, 500, 502, 503, 504) and tentativa < max_tentativas:
                    espera = min(30, 5 * (2 ** (tentativa - 1))) + random.uniform(0, 3)
                    log(f"{modelo} indisponível ({e.code}). Nova tentativa em {espera:.1f}s...")
                    time.sleep(espera)
                    continue
                log(ultimo_erro)
                sys.exit(1)
            except (urllib.error.URLError, TimeoutError, OSError) as e:
                ultimo_erro = f"Erro de rede ao chamar Gemini: {e}"
                if tentativa < max_tentativas:
                    espera = min(30, 5 * (2 ** (tentativa - 1))) + random.uniform(0, 3)
                    log(f"{ultimo_erro}. Nova tentativa em {espera:.1f}s...")
                    time.sleep(espera)
                    continue
                log(ultimo_erro)
                sys.exit(1)
        if data is not None:
            break

    if data is None:
        log(ultimo_erro or "Falha ao obter resposta do Gemini após tentativas.")
        sys.exit(1)

    candidates = data.get("candidates") or []
    parts = ((candidates[0].get("content") or {}).get("parts") or []) if candidates else []
    texto = str((parts[0].get("text") if parts else "") or "").strip()
    texto = re.sub(r"^```(?:json)?\s*", "", texto)
    texto = re.sub(r"\s*```$", "", texto).strip()

    try:
        itens = json.loads(texto)
    except json.JSONDecodeError as e:
        log(f"Falha ao interpretar JSON retornado pelo Gemini: {e}")
        log(f"Texto bruto: {texto}")
        sys.exit(1)

    if not isinstance(itens, list) or not itens:
        log("Resposta do Gemini não retornou uma lista válida.")
        sys.exit(1)

    itens_validos = [x for x in itens[:5] if isinstance(x, dict)]
    if not itens_validos:
        log("Resposta do Gemini não contém objetos válidos.")
        sys.exit(1)

    log(f"Gemini retornou {len(itens_validos)} itens válidos.")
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
        log("Nenhum item válido para inserir no Supabase.")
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
        log(f"Enviando {len(payload)} itens para {url}...")
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            criados = json.loads(raw) if raw else []
            log(f"HTTP {resp.status} | Sucesso! {len(criados)} produtos inseridos.")
            if not criados:
                log("Falha: Supabase retornou 0 linhas inseridas (verifique RLS ou chave).")
                sys.exit(1)
    except urllib.error.HTTPError as e:
        detalhe = e.read().decode("utf-8", errors="ignore")
        log(f"Erro ao gravar no Supabase ({e.code}): {detalhe}")
        sys.exit(1)
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        log(f"Erro de rede ao gravar no Supabase: {e}")
        sys.exit(1)


if __name__ == "__main__":
    log("Iniciando radar.py...")
    if not GEMINI_API_KEY or not SUPABASE_URL or not SUPABASE_KEY:
        log("Erro: variáveis de ambiente obrigatórias ausentes.")
        sys.exit(1)
    produtos = chamar_gemini()
    salvar_no_supabase(produtos)
