"""
Circuit Breaker (interruptor de circuito) hecho a mano, sin librerías.

Idea: si el servicio de IA falla varias veces seguidas, dejamos de llamarlo un tiempo
("abrimos el circuito") para no hacer esperar al usuario ni saturar un servicio caído.
Es como el interruptor de la luz de una casa: ante un problema, corta y protege al resto.

Estados:
  - CERRADO      -> todo normal, las llamadas pasan.
  - ABIERTO      -> tras N fallos seguidos; NO se llama a la IA, se usa el fallback directamente.
  - SEMI-ABIERTO -> pasado el tiempo de espera, se deja pasar UNA llamada de prueba:
                    si funciona -> CERRADO; si falla -> ABIERTO otra vez.
"""
import time

CERRADO = "cerrado"
ABIERTO = "abierto"
SEMI_ABIERTO = "semi-abierto"


class CircuitBreaker:
    def __init__(self, fallos_para_abrir: int, segundos_abierto: int):
        self.fallos_para_abrir = fallos_para_abrir   # p. ej. 3 fallos consecutivos
        self.segundos_abierto = segundos_abierto     # p. ej. 30 s sin llamar a la IA
        self.estado = CERRADO
        self.fallos_seguidos = 0
        self.abierto_desde = 0.0
        self.prueba_en_curso = False                 # en semi-abierto solo pasa UNA llamada

    def estado_actual(self) -> str:
        """Devuelve el estado, pasando de ABIERTO a SEMI-ABIERTO si ya se cumplió la espera."""
        if self.estado == ABIERTO and time.time() - self.abierto_desde >= self.segundos_abierto:
            self.estado = SEMI_ABIERTO
            self.prueba_en_curso = False
        return self.estado

    def puede_pasar(self) -> bool:
        """¿Dejamos pasar esta llamada hacia la IA?"""
        estado = self.estado_actual()
        if estado == CERRADO:
            return True
        if estado == SEMI_ABIERTO and not self.prueba_en_curso:
            self.prueba_en_curso = True              # esta es la llamada de prueba
            return True
        return False                                 # ABIERTO (o ya hay una prueba en curso)

    def registrar_exito(self) -> None:
        """La IA respondió bien: reiniciamos el contador y cerramos el circuito."""
        self.fallos_seguidos = 0
        self.estado = CERRADO
        self.prueba_en_curso = False

    def registrar_fallo(self) -> None:
        """La IA falló: sumamos un fallo y abrimos si se alcanzó el límite (o falló la prueba)."""
        self.fallos_seguidos += 1
        if self.estado == SEMI_ABIERTO or self.fallos_seguidos >= self.fallos_para_abrir:
            self.estado = ABIERTO
            self.abierto_desde = time.time()
            self.prueba_en_curso = False

    def esta_abierto(self) -> bool:
        return self.estado_actual() == ABIERTO
