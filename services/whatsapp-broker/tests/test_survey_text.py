"""C05 · qué texto es comentario de la encuesta (#72): frases reales en los dos sentidos."""
import pytest

from app.survey_text import for_current_event, is_comment, wants_sales

COMMENTS = [
    "La boda estuvo hermosa, muchas gracias", "Mis XV quedaron increíbles, gracias", "Muy buen lugar para una boda", "Fue la boda más bonita que he visto",
    "Los meseros tardaron unos 40 minutos", "Podrían mejorar la información del estacionamiento", "Me gustaría que hubiera más información en la entrada",
    "Quiero felicitar a los meseros, la información fue clara", "Quisiera que la próxima atiendan más rápido las mesas",
    "Queremos agradecer a Carlos por atender y contactarnos siempre", "Todo bien pero el 12 de diciembre nos cambiaron el menú sin avisar",
    "Nos cobraron $3,500 de más y el 12 de diciembre nos cambiaron el menú sin avisar", "Quiero agradecer la fiesta tan bonita",
    "Podrían dar más información a los invitados", "Quisiera que hubiera más meseros", "Nos llamaron tarde",
    "Quiero felicitarlos por la boda de mi hija", "Quiero ver más opciones veganas", "Me gustaría el salón más iluminado",
]
FOLLOW_UPS = ["Gracias", "Muchas gracias a ustedes", "👍", "ok", "pero el DJ llegó una hora tarde", "También faltó hielo"]
ONLY_IF_ASKED = [  # menciona ventas, a un asesor o pregunta: sin haber pedido el comentario, gana la ruta de siempre
    "Podrían mejorar los precios de la barra", "Quiero decirles que los precios de la barra se me hicieron caros", "El asesor fue muy amable",
    "Al momento de apartar nos prometieron valet y no hubo", "¿Por qué no había hielo?",
    "Nos gustaría que los precios de las bebidas bajaran", "Podrían contratar más meseros",
]
SALES = [
    "asesor", "asesor por favor", "Informes por favor", "Pásame con un asesor", "Quiero hablar con alguien, un asesor", "Quiero hablar con un asesor",
    "Me pueden marcar?", "Me puedes cotizar unos XV años?", "Necesito una cotización", "Quiero apartarlo", "Quiero reservar otra fecha", "Quiero más información",
    "Hola, me interesa rentar el salón", "Quiero hacer una fiesta con ustedes", "Quiero hacer los XV de mi hija con ustedes", "Me pueden pasar los precios",
    "¿Cuánto cuesta una boda para 150 personas?", "¿Tienen disponible en mayo?", "Los XV de mi hija son el 28 de agosto 2027, ¿tienen libre?",
    "Hola, quiero informes para una boda de 200 personas en junio", "Hola buenas tardes, busco salón para unos XV", "Quiero agendar una cita",
    "Estoy interesada en el salón para el bautizo de mi hijo", "Me interesa el salón", "info porfa", "Nos gustaría hacer ahí la boda de mi hija",
    "cuanto cuesta para 150 personas", "Que me marque un asesor", "Mándame la cotización porfa", "precio para 100 personas", "Me pasas el costo porfa",
    "tienen fechas disponibles en mayo", "que precio tiene el salon para una boda", "Necesito hablar con el gerente", "Cotización para 200 personas",
    "Quiero festejar ahí el cumpleaños de mi mamá", "Quisiera ver el salón otra vez para la boda de mi hermana", "Quiero rentar el jardín para diciembre",
]


@pytest.mark.parametrize("text", COMMENTS)
def test_un_comentario_lo_es_mientras_la_encuesta_lo_espera(text):
    assert [is_comment(text, phase, human=False) for phase in ("RATING", "COMMENT")] == [True] * 2


@pytest.mark.parametrize("text", FOLLOW_UPS)
def test_lo_que_sigue_a_las_gracias_se_suma_y_no_abre_un_lead(text):
    assert is_comment(text, "DONE", human=False)


@pytest.mark.parametrize("text", ONLY_IF_ASKED)
def test_lo_dudoso_solo_es_comentario_si_se_pidio(text):
    assert [is_comment(text, phase, human=False) for phase in ("RATING", "COMMENT", "DONE")] == [False, True, False]


@pytest.mark.parametrize("text", SALES)
def test_pedir_ventas_o_un_asesor_nunca_es_comentario(text):
    assert not any(is_comment(text, phase, human=False) for phase in ("RATING", "COMMENT", "DONE"))


@pytest.mark.parametrize("text", ["El 21 de agosto 2027, unos 90 invitados", "20 de marzo 2027", "$80,000"])
def test_un_dato_suelto_contesta_al_bot_de_ventas_si_nadie_pidio_el_comentario(text):
    assert not is_comment(text, "RATING", human=False)


def test_con_un_vendedor_en_la_conversacion_solo_cuenta_si_se_pidio():
    assert [is_comment("Sí, perfecto", phase, human=True) for phase in ("RATING", "COMMENT", "DONE")] == [False, True, False]


@pytest.mark.parametrize("text,wins", [
    ("Soy alérgica a los mariscos", True), ("¿Cuál es mi mesa?", True), ("A qué hora es la recepción", True), ("Necesito silla para bebé", True),
    ("La silla del novio estaba rota", False), ("Que pusieran más luz en el estacionamiento", False),
])
def test_lo_que_va_al_evento_vigente_del_invitado(text, wins):
    assert for_current_event(text) is wins


@pytest.mark.parametrize("text", ["Oigan, olvidé mi bolsa en el salón", "Gracias, necesito mi factura", "Perfecto, tienen fechas en mayo", "Va, y para mi hermana unos XV en mayo"])
def test_despues_de_las_gracias_un_tema_nuevo_recibe_respuesta(text):
    assert not is_comment(text, "DONE", human=False)


OWN_EVENT = [
    "cotizar", "¿Qué paquetes manejan?", "Buenas tardes, busco un lugar para los XV de mi hija", "¿Tienen salones para 100 personas?", "¿Rentan el salón?",
    "Boda para 200 personas", "Necesito una persona que me atienda", "¿Hacen bodas?", "¿Cuánto cobran por una boda?", "Planeo mi boda para junio 2027",
    "Me caso en junio y quiero ver el salón", "¿Puedo ir a conocer el salón?", "Información por favor", "¿Tienen promociones?", "¿Cuál es la capacidad del salón?",
    "Hola, vi su anuncio en Facebook", "Hola, me interesa", "Quiero hablar con el salón", "¿Me pueden atender?", "¿Dónde están ubicados?",
]


@pytest.mark.parametrize("text", SALES + OWN_EVENT)
def test_un_invitado_de_un_evento_cancelado_con_un_evento_propio_va_a_ventas(text):
    assert wants_sales(text)


@pytest.mark.parametrize("text", [
    "Hola", "Buenas tardes", "¿A qué hora es la boda?", "¿Dónde es la fiesta?", "¿Sigue en pie la boda?", "Qué pena, gracias por avisar", "Sí voy a ir", "Ok gracias",
    "Soy alérgico a la nuez", "¿Cancelaron la boda del 20 de marzo de 2027?", "¿Por qué se canceló?", "¿Es verdad que cancelaron el evento para el que tengo mi invitación?",
])
def test_lo_que_pregunta_por_el_evento_cancelado_no_abre_un_prospecto(text):
    assert not wants_sales(text)


@pytest.mark.parametrize("text", ["soy celiaca", "no puedo comer nuez", "somos intolerantes a la lactosa"])
def test_una_alergia_gana_al_comentario_de_la_encuesta(text):
    assert for_current_event(text) is True
