"""Security-review (ALTO) · SPRINT11_DISENO §6.4, P-44 guardarraíl 1: los fragmentos EVENTO viven en el índice del tenant,
así que la búsqueda los filtra. El bot comercial nunca recupera EVENTO; el invitado del evento A solo lee EVENTO de A."""
import uuid

from app import bot, llm, rag
from tests.conftest import fake_embed

EVENT_A, EVENT_B, LOC = str(uuid.uuid4()), str(uuid.uuid4()), str(uuid.uuid4())
DOC_A = ("Evento: Boda Camila y Andrés. Menú: medallón de res. La recepción es a las 19:00. "
         "Lugar: Salón Gran Imperial, Avenida Roble 300.")
DOC_B = ("Evento: XV Sofía Garza. Menú: salmón glaseado. La recepción es a las 20:30. "
         "Lugar: Jardín Principal, Calzada del Valle 410.")
DOCS = [{"source_type": "EVENTO", "source_id": EVENT_A, "text": DOC_A},
        {"source_type": "EVENTO", "source_id": EVENT_B, "text": DOC_B},
        {"source_type": "RECINTO", "source_id": LOC, "text": "Recinto: Salón Gran Imperial. Aforo para banquete: 500 personas."}]


class EchoLLM:
    """Repite los datos que recibió: así cualquier fragmento recuperado aparece en la respuesta."""

    def chat(self, messages, busy, schema=None):
        datos = messages[-1]["content"].split("<datos>\n", 1)[-1].split("\n</datos>", 1)[0]
        return llm.Reply(datos.replace("\n", " "), "eco", "CPU")


def _ask(tid, question, scope=None):
    extra = {"scope": scope} if scope else {}
    return bot.answer(tid, question, model=EchoLLM(), embed=fake_embed, busy=False, rerank=False, **extra)


def test_un_lead_que_pregunta_por_el_evento_de_otro_cliente_no_recibe_nada_de_ese_evento(core):
    tid = str(uuid.uuid4())
    core["docs"][tid] = DOCS  # lo que devuelve /knowledge del core-api: incluye EVENTO
    for question in ("¿Cuál es el menú de la boda Camila y Andrés?", "¿A qué hora es la recepción de los XV Sofía Garza?",
                     "Lugar del evento: Salón Gran Imperial, Avenida Roble 300"):
        a = _ask(tid, question)
        assert all(h["source_type"] != "EVENTO" for h in a.retrieved)
        for secret in ("medallón", "19:00", "Roble 300", "salmón", "20:30", "Calzada del Valle"):
            assert secret not in a.text, (question, a.text)


def test_el_invitado_del_evento_a_nunca_ve_datos_del_evento_b(core):
    tid = str(uuid.uuid4())
    core["docs"][tid] = DOCS
    rag.sync(tid, DOCS, embed=fake_embed)
    scope = rag.Scope(event_id=EVENT_A, location_id=LOC)
    hits = rag.search(tid, "Menú y recepción de los XV Sofía Garza en el Jardín Principal", k=8, embed=fake_embed, scope=scope)
    assert DOC_B not in {h.text for h in hits}
    a = _ask(tid, "¿Cuál es el menú y a qué hora es la recepción de los XV Sofía Garza?", scope)
    assert "salmón" not in a.text and "20:30" not in a.text
