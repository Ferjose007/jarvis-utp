"""
Modelo de datos en PostgreSQL con SQLAlchemy 2 (modo síncrono) + psycopg 3.

Las tablas se crean al iniciar si no existen (sin Alembic, para mantenerlo simple).
La búsqueda de texto usa el full-text search nativo de PostgreSQL en español.
"""
import logging
import time
from datetime import datetime, timezone

from sqlalchemy import (URL, Computed, DateTime, ForeignKey, Index, Integer, String, Text,
                        create_engine, text)
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

from . import config

log = logging.getLogger(config.SERVICIO)

url = URL.create("postgresql+psycopg", username=config.POSTGRES_USER,
                 password=config.POSTGRES_PASSWORD, host=config.DB_HOST,
                 port=config.DB_PORT, database=config.POSTGRES_DB)
# pool_pre_ping: comprueba la conexión antes de usarla (si la BD se reinició, reconecta solo).
motor = create_engine(url, pool_pre_ping=True, pool_size=5, max_overflow=5)
Sesion = sessionmaker(bind=motor, expire_on_commit=False)


def ahora() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Mensaje(Base):
    __tablename__ = "mensajes"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    usuario_id: Mapped[str] = mapped_column(String(64), index=True)
    rol: Mapped[str] = mapped_column(String(16))            # 'usuario' | 'asistente'
    contenido: Mapped[str] = mapped_column(Text)
    fuente: Mapped[str | None] = mapped_column(String(16))   # 'ia' | 'cache' | 'modo_basico'
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora)


class Documento(Base):
    __tablename__ = "documentos"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nombre: Mapped[str] = mapped_column(String(255))
    curso: Mapped[str] = mapped_column(String(120), index=True)
    ruta_archivo: Mapped[str] = mapped_column(String(500))
    paginas: Mapped[int] = mapped_column(Integer)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora)


class Fragmento(Base):
    __tablename__ = "fragmentos"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    documento_id: Mapped[int] = mapped_column(ForeignKey("documentos.id", ondelete="CASCADE"))
    curso: Mapped[str] = mapped_column(String(120), index=True)
    texto: Mapped[str] = mapped_column(Text)
    # Columna GENERADA por PostgreSQL: el texto convertido a "lexemas" en español
    # (quita tildes de género/número, stopwords, etc.). Se actualiza sola al insertar.
    busqueda = mapped_column(TSVECTOR, Computed("to_tsvector('spanish', texto)", persisted=True))
    # Índice GIN: hace rápida la búsqueda full-text aunque haya miles de fragmentos.
    __table_args__ = (Index("ix_fragmentos_busqueda", "busqueda", postgresql_using="gin"),)


class Recordatorio(Base):
    __tablename__ = "recordatorios"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # id único que genera el gateway: si el worker reintenta, no se crea un duplicado.
    id_solicitud: Mapped[str | None] = mapped_column(String(64), unique=True)
    usuario_id: Mapped[str] = mapped_column(String(64), index=True)
    texto: Mapped[str] = mapped_column(Text)
    fecha_entrega: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    estado: Mapped[str] = mapped_column(String(16), default="pendiente")  # 'pendiente' | 'notificado'
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora)


def iniciar_bd(intentos: int = 10, espera: float = 3.0) -> None:
    """Reintenta conectar hasta 10 veces (la BD puede tardar en arrancar) y crea las tablas."""
    for intento in range(1, intentos + 1):
        try:
            with motor.connect() as con:
                con.execute(text("SELECT 1"))
            Base.metadata.create_all(motor)
            log.info("Conectado a PostgreSQL y tablas listas", extra={"datos": {"intento": intento}})
            return
        except Exception as e:
            log.warning("PostgreSQL no disponible, reintentando",
                        extra={"datos": {"intento": intento, "error": str(e)[:200]}})
            time.sleep(espera)
    raise RuntimeError("No se pudo conectar a PostgreSQL tras varios intentos")


def bd_disponible() -> bool:
    try:
        with motor.connect() as con:
            con.execute(text("SELECT 1"))
        return True
    except Exception:
        return False
