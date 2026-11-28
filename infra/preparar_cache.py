"""Validate deployment data and generate GTFS/history caches during image build."""
from pathlib import Path

from monitor_rt.gtfs_index import DATA_DIR, IndiceRedeRT


def main() -> None:
    data_dir = Path(DATA_DIR)
    required = [
        data_dir / "referencias" / "gtfs_schedule.zip",
        data_dir / "historico",
        data_dir / "caso-adicional",
        data_dir / "caso-principal",
    ]
    missing = [str(path) for path in required if not path.exists()]
    if missing:
        raise SystemExit(
            "Dados ausentes: " + ", ".join(missing)
            + ". Execute git submodule update --init --recursive antes do build."
        )
    if not any((data_dir / "historico").glob("chegadas-observadas-*.csv.gz")):
        raise SystemExit("Histórico de chegadas ausente; confira o submódulo de dados.")
    rede = IndiceRedeRT(data_dir=str(data_dir), carregar_historico=True)
    if not rede.servicos_info or not rede.stops or not rede.med_trecho:
        raise SystemExit("Índice GTFS ou histórico vazio; build interrompido.")
    print(
        f"Cache pronto: {len(rede.servicos_info)} linhas, "
        f"{len(rede.stops)} pontos, {len(rede.med_trecho)} trechos calibrados."
    )


if __name__ == "__main__":
    main()
