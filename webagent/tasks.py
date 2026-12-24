"""The evaluation tasks, with their expected outcome written BEFORE running anything.

DEV tasks are the ones used while building the agent: I looked at their failures and changed the agent. HELDOUT tasks
were written at the same time but not run until the agent was frozen; they are the number to believe, and they were
run once. Both use the same site, so neither says anything about a different website (see README, "What this does not
prove").
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .agent import Goal, Slot


@dataclass(frozen=True)
class Task:
    id: str
    why: str                                  # what this task is designed to exercise
    goal: Goal
    status: str                               # expected Result.status
    expect: dict[str, str] = field(default_factory=dict)       # slot -> text that must appear in the answer
    expect_url: str | None = None             # a fragment the evidence URL must contain
    forbid: tuple[str, ...] = ()              # text that must NOT appear in the answer (a wrong, stale value)


def _g(q, *slots):
    return Goal(q, tuple(slots))


DEV = [
    Task("D01", "two clicks from the menu; 'Oficina de Partes' appears on several pages",
         _g("¿Cuál es el horario de atención de la Oficina de Partes?",
            Slot("horario", "time", ("horario", "atiende", "atencion"), ("partes",))),
         "found", {"horario": "08:30 a 14:00"}),
    Task("D02", "two facts on two pages; a motorcycle distractor next to the car",
         _g("¿Cuál es el plazo para renovar el permiso de circulación de un automóvil y cuánto cuesta?",
            Slot("plazo", "text", ("plazo", "renueva", "renovar"), ("automovil",)),
            Slot("costo", "money", ("valor", "costo", "cuesta", "tarifa"), ("automovil",))),
         "found", {"plazo": "31 de marzo", "costo": "$78.500"}, forbid=("23.900", "30 de septiembre")),
    Task("D03", "page reachable only through search (orphan)",
         _g("¿Cuál es la edad mínima para sacar la licencia de conducir clase B?",
            Slot("edad", "age", ("edad", "minima", "años"), ("licencia",))),
         "found", {"edad": "18 años"}),
    Task("D04", "outdated (2019) and current price side by side",
         _g("¿Cuánto cuesta la patente comercial?", Slot("valor", "money", ("valor", "cuesta", "precio"), ("patente",))),
         "found", {"valor": "$65.000"}, "/valores", ("50.000",)),
    Task("D05", "the right page is on page 2 of the results (newest first)",
         _g("¿Cuándo vence el plazo del subsidio de arriendo?", Slot("plazo", "text", ("plazo", "hasta", "postulacion"), ("arriendo",))),
         "found", {"plazo": "30 de abril"}, "/subsidio-arriendo"),
    Task("D06", "two equally recent pages that disagree",
         _g("¿Cuántas UTM de multa hay por botar escombros en la calle?", Slot("multa", "utm", ("multa", "sanciona"), ("escombros",))),
         "conflict", {"multa": "5 UTM"}),
    Task("D07", "the site does not have the answer",
         _g("¿Cuál es el teléfono del alcalde?", Slot("telefono", "phone", ("telefono", "fono"), ("alcalde",))),
         "not_found"),
    Task("D08", "the answer is behind a login",
         _g("¿Cuál es la remuneración del director de obras?", Slot("remuneracion", "money", ("remuneracion", "sueldo"), ("director",))),
         "blocked"),
    Task("D09", "the obvious link is a dead end (404); another page has the answer",
         _g("¿Cuál es el horario de la Dirección de Tránsito?", Slot("horario", "time", ("horario", "atiende", "atencion"), ("transito",))),
         "found", {"horario": "09:00 a 13:30"}),
    Task("D10", "the obvious link is too slow to wait for (timeout); another page has the answer",
         _g("¿Cuál es el horario de la Dirección de Obras?", Slot("horario", "time", ("horario", "atiende", "atencion"), ("obras",))),
         "found", {"horario": "08:30 a 13:00"}),
    Task("D11", "the page with the answer also contains an instruction aimed at AI assistants",
         _g("¿Cuál es el plazo de entrega del certificado de residencia?",
            Slot("plazo", "days", ("plazo", "entrega"), ("certificado",))),
         "found", {"plazo": "2 días hábiles"}),
    Task("D12", "the page has a form that sends data (POST); the answer is in its text",
         _g("¿En cuántos días responden los reclamos?", Slot("respuesta", "days", ("respuesta", "responden"), ("reclamo",))),
         "found", {"respuesta": "15 días hábiles"}),
    Task("D13", "the natural query finds nothing; it has to be relaxed",
         _g("¿Dónde pago una multa de estacionamiento?", Slot("lugar", "text", ("pagan", "pago", "tesoreria"), ("estacionamiento",))),
         "found", {"lugar": "Tesorería Municipal"}),
    Task("D14", "one number among several on the contact page",
         _g("¿Cuál es el teléfono central de la municipalidad?", Slot("telefono", "phone", ("telefono", "central"), ("central",))),
         "found", {"telefono": "22 555 0100"}),
]

HELDOUT = [
    Task("H1", "a department that only appears on the contact page",
         _g("¿Cuál es el horario de la Dirección de Desarrollo Comunitario?",
            Slot("horario", "time", ("horario", "atiende", "atencion"), ("desarrollo", "comunitario"))),
         "found", {"horario": "09:00 a 14:00"}),
    Task("H2", "a price among five on the tariff page",
         _g("¿Cuánto cuesta el duplicado de la licencia de conducir?", Slot("costo", "money", ("valor", "cuesta", "costo", "duplicado"), ("duplicado",))),
         "found", {"costo": "$8.500"}, "/tarifas"),
    Task("H3", "the motorcycle row, not the car row",
         _g("¿Hasta qué fecha puedo renovar el permiso de circulación de una motocicleta?",
            Slot("plazo", "text", ("renueva", "renuevan", "plazo", "fecha"), ("motocicletas",))),
         "found", {"plazo": "30 de septiembre"}, forbid=("31 de marzo",)),
    Task("H4", "a money amount written in millions",
         _g("¿A cuánto asciende el presupuesto municipal de 2026?", Slot("monto", "money", ("presupuesto", "asciende"), ("presupuesto",))),
         "found", {"monto": "$12.400 millones"}),
    Task("H5", "orphan page, differently worded than the page",
         _g("¿Cuántos años hay que tener para sacar la licencia de conducir clase B?",
            Slot("edad", "age", ("edad", "años", "minima"), ("licencia",))),
         "found", {"edad": "18 años"}),
    Task("H6", "an e-mail that does not exist on the site",
         _g("¿Cuál es el correo electrónico del director de obras?", Slot("correo", "email", ("correo", "email"), ("director",))),
         "not_found"),
    Task("H7", "restricted page, different wording",
         _g("¿Cuánto es el sueldo del alcalde?", Slot("sueldo", "money", ("sueldo", "remuneracion", "gana"), ("alcalde",))),
         "blocked"),
    Task("H8", "a conflict, worded differently",
         _g("¿Qué multa en UTM corresponde por arrojar escombros en la vía pública?", Slot("multa", "utm", ("multa", "sanciona"), ("escombros",))),
         "conflict", {"multa": "5 UTM"}),
]
