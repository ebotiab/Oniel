"""Configuración leída del entorno. Todo funciona en local sin credenciales."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ONIEL_", env_file=".env", extra="ignore")

    # En producción DATABASE_URL es la cadena de conexión de la base (docs/despliegue.md); en local
    # usamos el contenedor de docker-compose.
    database_url: str = Field(
        default="postgresql://oniel:oniel@localhost:5433/oniel",
        validation_alias=AliasChoices("ONIEL_DATABASE_URL", "DATABASE_URL"),
    )
    environment: str = Field(
        default="local", validation_alias=AliasChoices("ONIEL_ENVIRONMENT", "LOGFIRE_ENVIRONMENT")
    )
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    data_dir: Path = BACKEND_DIR / "data"
    default_line_id: str = "lav-madrid-sevilla"
    #: Líneas cargadas por `import all`, en orden: la primera define los nodos compartidos.
    line_ids: list[str] = [
        "lav-madrid-sevilla",
        "convencional-madrid-alcazar-cordoba",
        "manzanares-ciudad-real",
        "espeluy-jaen",
        "linares-baeza-moreda-granada",
        "alcazar-albacete",
        "lav-cordoba-malaga",
        "lav-antequera-granada",
        "enlace-gobantes-bobadilla",
        "lav-madrid-barcelona",
        "lav-madrid-valencia",
        "baipas-zaragoza",
        "baipas-lleida",
        "lav-albacete-alicante",
        "lav-monforte-murcia",
        "valencia-castello-tarragona",
        "enlace-monforte-del-cid",
        "lav-madrid-valladolid",
        "lav-olmedo-ourense",
        "lav-ourense-santiago",
        "eje-atlantico",
        "enlace-conxo",
        "madrid-plasencia",
        "lav-plasencia-badajoz",
        "enlace-el-chaparral-arroyo-de-la-herrera",
        "ramal-merida",
        "monfrague-caceres",
        "lav-valladolid-leon",
        "lav-venta-de-banos-burgos",
        "leon-oviedo-gijon",
        "burgos-miranda-vitoria",
        "sevilla-cadiz",
        "lav-barcelona-figueres",
        "lav-la-sagra-toledo",
        "lav-zaragoza-huesca",
        "barcelona-girona-portbou",
        "tarragona-barcelona",
        "valencia-xativa-alicante",
        "madrid-avila-valladolid",
        "palencia-santander",
        "zaragoza-castejon-logrono",
        "castejon-pamplona",
        "miranda-bilbao",
        "logrono-miranda",
        "sevilla-huelva",
        "enlace-soto-de-cerrato",
        "enlace-aljucen-la-garrovilla",
        "enlace-atocha-chamartin",
        "vitoria-irun",
        "enlace-la-encina-caudete",
        "enlace-principe-pio-pinar",
        "avila-salamanca",
        "medina-del-campo-salamanca",
        "enlace-medina-av-salamanca",
        "pamplona-altsasu",
        "enlace-altsasu-vitoria",
        "llers-frontera-pertus",
        "tortosa-l-aldea",
        "salou-tarragona",
        "portbou-iberico",
        "portbou-estandar",
        "lleida-la-pobla",
        "badajoz-elvas",
        "enlace-blancales-yeles",
        "barcelona-sants-franca",
        "sant-vicenc-vilafranca",
        "hospitalet-sants",
        "enlace-perales-del-rio",
        "enlace-jesus-joaquin-sorolla",
        "lleida-valls-sant-vicenc",
        "la-plana-reus",
        "reus-bif-vila-seca",
        "zaragoza-delicias-miraflores",
        "miraflores-caspe-reus",
        "miraflores-tardienta-lleida",
        "enlace-cambiador-zaragoza",
        "canfranc-huesca",
        "zaragoza-teruel-sagunt",
        "enlace-pasillo-verde",
        "villalba-segovia",
        "guadalajara-casetas",
        "madrid-guadalajara",
        "torralba-soria",
        "valladolid-burgos",
        "venta-de-banos-palencia",
        "ramal-magaz",
        "palencia-leon",
        "enlace-cambiador-villamuriel",
        "enlace-cambiador-burgos",
        "enlace-cambiador-vilecha",
        "enlace-cambiador-clasificacion",
        "enlace-quintana-raneros",
        "villabona-aviles",
        "astorga-ponferrada",
        "ponferrada-monforte",
        "monforte-ourense",
        "monforte-lugo-coruna",
        "betanzos-ferrol",
        "ferrol-ribadeo",
        "ribadeo-pravia",
        "pravia-trubia",
        "oviedo-trubia",
        "oviedo-llanes-santander",
        "santander-bilbao-concordia",
        "asuncion-aranguren",
        "xativa-alcoi",
        "bobadilla-ronda-algeciras",
        "ourense-vigo-guixar",
        "guillarei-tui",
        "enlace-guillarei",
        "angueira-vilagarcia",
        "faxil-san-amaro",
        "arcade-redondela",
        "conv-ourense-santiago",
        "medina-zamora-sanabria",
        "caceres-valencia-de-alcantara",
        "merida-zafra-los-rosales",
        "zafra-huelva",
        "cordoba-sevilla-convencional",
        "ciudad-real-puertollano-merida",
        "utrera-osuna-bobadilla",
        "antequera-av-las-maravillas",
        "enlace-cambiador-antequera",
        "moreda-guadix-almeria",
        "enlace-moreda",
        "murcia-cartagena",
        "alicante-elx-murcia",
        "chinchilla-murcia",
        "rampa-pajares",
        "variante-olloniego",
        "villallana-ujo",
        "la-isla-san-nicolas",
        "enlace-bif-la-isla",
        "enlace-montijo-este",
        "enlace-montijo-oeste",
        "enlace-cambiador-majarabique",
        "enlace-tunel-sol",
        "bobadilla-el-chorro-malaga",
    ]


@lru_cache
def get_settings() -> Settings:
    return Settings()
