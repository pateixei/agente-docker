"""
Cliente CLI no estilo chat para interagir com o agente LangGraph.
Conecta à API do agente rodando no container Docker.
"""

import argparse
import json
import urllib.request
import urllib.error

DEFAULT_BASE_URL = "http://localhost:8000"


def main():
    parser = argparse.ArgumentParser(description="Chat CLI para o agente LangGraph")
    parser.add_argument(
        "--url", default=DEFAULT_BASE_URL, help=f"URL base do agente (default: {DEFAULT_BASE_URL})"
    )
    args = parser.parse_args()
    api_url = args.url.rstrip("/") + "/chat"

    print(f"🤖 Chat com Agente LangGraph (Azure AI Foundry)")
    print(f"   Conectando em: {args.url}")
    print("   Digite 'sair' para encerrar.\n")

    while True:
        try:
            user_input = input("Você: ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nAté logo!")
            break

        if not user_input:
            continue
        if user_input.lower() in ("sair", "exit", "quit"):
            print("Até logo!")
            break

        data = json.dumps({"message": user_input}).encode("utf-8")
        req = urllib.request.Request(
            api_url, data=data, headers={"Content-Type": "application/json"}
        )
        try:
            with urllib.request.urlopen(req) as resp:
                result = json.loads(resp.read().decode("utf-8"))
                print(f"Agente: {result['reply']}\n")
        except urllib.error.URLError as e:
            print(f"Erro de conexão: {e}. O container está rodando?\n")


if __name__ == "__main__":
    main()
