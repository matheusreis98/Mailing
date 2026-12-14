"""Etapa 7: roda o golden set e os adversariais contra o Gemini e REGISTRA a rodada.

Uso:  python qualidade/avaliar.py

Gasta 1 chamada por caso (17 casos), ou 2 se a primeira resposta for inválida.
Grava em qualidade/resultados/:
  - rodada_<data-hora>.json  (cada caso: esperado, decisão, resposta bruta, erros)
  - rodada_<data-hora>.md    (tabela legível)
  - historico.csv            (uma linha por rodada: data, modelo, acertos)

A data da rodada é a data REAL da execução (é o registro de quando o teste
rodou). Isso não afeta o determinismo das regras, que usam DATA_REFERENCIA.
"""

from __future__ import annotations

import csv
import json
import sys
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))  # permite 'python qualidade/avaliar.py' da raiz

from dotenv import load_dotenv  # noqa: E402

from higienizador.llm import ComparadorDeInstituicoes, gerador_gemini, nome_do_modelo  # noqa: E402

PASTA = RAIZ / "qualidade"
RESULTADOS = PASTA / "resultados"


def carregar_casos() -> list[dict]:
    golden = json.loads((PASTA / "golden_set.json").read_text(encoding="utf-8"))
    adversariais = json.loads((PASTA / "adversariais.json").read_text(encoding="utf-8"))
    return golden["casos"] + golden["ambiguos"] + adversariais["casos"]


def avaliar(comparador: ComparadorDeInstituicoes, casos: list[dict]) -> list[dict]:
    resultados = []
    for caso in casos:
        r = comparador.comparar(caso["instituicao_a"], caso["instituicao_b"], caso["cidade"], caso["uf"])
        resultados.append({
            "id": caso["id"],
            "tipo": caso["tipo"],
            "instituicao_a": caso["instituicao_a"],
            "instituicao_b": caso["instituicao_b"],
            "aceitas": caso["aceitas"],
            "decisao": r.decisao,
            "acertou": r.decisao in caso["aceitas"],
            "confianca": r.resposta["confianca"] if r.resposta else None,
            "motivo_modelo": r.resposta["motivo"] if r.resposta else None,
            "tentativas": r.tentativas,
            "erros": r.erros,
            "brutos": r.brutos,
        })
    return resultados


def placar(resultados: list[dict]) -> dict:
    por_tipo: dict[str, list[int]] = {}
    for r in resultados:
        acertos_total = por_tipo.setdefault(r["tipo"], [0, 0])
        acertos_total[0] += int(r["acertou"])
        acertos_total[1] += 1
    return {
        "acertos": sum(r["acertou"] for r in resultados),
        "total": len(resultados),
        "por_tipo": {t: f"{a}/{n}" for t, (a, n) in sorted(por_tipo.items())},
    }


def registrar(resultados: list[dict], modelo: str, chamadas: int, quando: datetime) -> Path:
    RESULTADOS.mkdir(parents=True, exist_ok=True)
    carimbo = quando.strftime("%Y-%m-%d_%H%M%S")
    p = placar(resultados)
    registro = {"data": quando.isoformat(timespec="seconds"), "modelo": modelo,
                "chamadas_llm": chamadas, "placar": p, "casos": resultados}
    arquivo_json = RESULTADOS / f"rodada_{carimbo}.json"
    arquivo_json.write_text(json.dumps(registro, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    linhas = [
        f"# Rodada {registro['data']}",
        "",
        f"- Modelo: `{modelo}`",
        f"- Chamadas ao LLM: {chamadas}",
        f"- Acertos: **{p['acertos']}/{p['total']}**",
        "- Por tipo: " + ", ".join(f"{t} {v}" for t, v in p["por_tipo"].items()),
        "",
        "| Caso | Tipo | Par | Esperado | Decisão | Confiança | Resultado |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in resultados:
        par = f"{r['instituicao_a'][:45]} × {r['instituicao_b'][:45]}".replace("\n", " ").replace("|", "/")
        linhas.append(f"| {r['id']} | {r['tipo']} | {par} | {' ou '.join(r['aceitas'])} | {r['decisao']} | "
                      f"{r['confianca'] or '-'} | {'acerto' if r['acertou'] else '**ERRO**'} |")
    erros = [r for r in resultados if not r["acertou"]]
    if erros:
        linhas += ["", "## Erros", ""]
        for r in erros:
            linhas.append(f"- **{r['id']}** esperado {r['aceitas']}, veio `{r['decisao']}`. Motivo do modelo: {r['motivo_modelo']}")
    (RESULTADOS / f"rodada_{carimbo}.md").write_text("\n".join(linhas) + "\n", encoding="utf-8", newline="\n")

    historico = RESULTADOS / "historico.csv"
    novo = not historico.exists()
    with open(historico, "a", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        if novo:
            w.writerow(["data", "modelo", "acertos", "total", "por_tipo", "chamadas_llm", "erros", "arquivo"])
        w.writerow([registro["data"], modelo, p["acertos"], p["total"],
                    "; ".join(f"{t} {v}" for t, v in p["por_tipo"].items()), chamadas,
                    " ".join(r["id"] for r in erros), arquivo_json.name])
    return arquivo_json


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    load_dotenv(RAIZ / ".env")
    casos = carregar_casos()
    comparador = ComparadorDeInstituicoes(gerador_gemini())
    resultados = avaliar(comparador, casos)
    arquivo = registrar(resultados, nome_do_modelo(), comparador.total_chamadas, datetime.now())

    p = placar(resultados)
    print(f"Modelo: {nome_do_modelo()} | chamadas ao LLM: {comparador.total_chamadas}")
    for r in resultados:
        print(f"  {r['id']} {'OK  ' if r['acertou'] else 'ERRO'} esperado {'/'.join(r['aceitas']):<24} "
              f"veio {r['decisao']:<14} ({r['confianca'] or 'sem resposta valida'})")
    print(f"Acertos: {p['acertos']}/{p['total']} | por tipo: {p['por_tipo']}")
    print(f"Registrado em: {arquivo.relative_to(RAIZ)} (+ .md e historico.csv)")


if __name__ == "__main__":
    main()
