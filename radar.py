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
                with urllib.request.urlopen(req, timeout=60) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                    break
            except urllib.error.HTTPError as e:
                detalhe = e.read().decode("utf-8", errors="ignore")
                ultimo_erro = f"Erro na API do Gemini ({e.code}): {detalhe}"
                if e.code in (429, 500, 502, 503, 504) and tentativa < 4:
                    espera = 5 * (2 ** (tentativa - 1))  # 5s, 10s, 20s
                    print(f"{modelo} indisponível ({e.code}). Tentando de novo em {espera}s...")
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

    return itens[:5]
