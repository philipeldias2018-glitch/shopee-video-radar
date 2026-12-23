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
                print(
                    f"Chamando Gemini ({modelo}), tentativa "
                    f"{tentativa}/{max_tentativas}..."
                )
                with urllib.request.urlopen(req, timeout=60) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                break
            except urllib.error.HTTPError as e:
                detalhe = e.read().decode("utf-8", errors="ignore")
                ultimo_erro = f"Erro na API do Gemini ({e.code}): {detalhe}"
                if e.code in (429, 500, 502, 503, 504) and tentativa < max_tentativas:
                    base = min(30, 5 * (2 ** (tentativa - 1)))
                    espera = base + random.uniform(0, 3)
                    print(
                        f"{modelo} indisponível ({e.code}). "
                        f"Nova tentativa em {espera:.1f}s..."
                    )
                    time.sleep(espera)
                    continue
                print(ultimo_erro)
                sys.exit(1)
            except (urllib.error.URLError, TimeoutError, OSError) as e:
                ultimo_erro = f"Erro de rede ao chamar Gemini: {e}"
                if tentativa < max_tentativas:
                    base = min(30, 5 * (2 ** (tentativa - 1)))
                    espera = base + random.uniform(0, 3)
                    print(
                        f"{ultimo_erro}. Nova tentativa em {espera:.1f}s..."
                    )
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
