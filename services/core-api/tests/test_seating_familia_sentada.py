"""R7 #123: el reparto automático no separa a una familia que cabe en su mesa (Operativo §2.4), sin base de datos."""
import uuid

from app.seating import Party, seat_by_group

IDS = [uuid.UUID(int=n) for n in range(1, 10)]


def test_quien_cabe_con_su_familia_no_pierde_el_lugar_ante_un_grupo_que_cabe_en_otra_mesa():
    uno = Party(IDS[0], "Familia", 4, table=1)
    dos, tres, cuatro, cinco = Party(IDS[1], "Familia", 2), Party(IDS[2], "Amigos", 3), Party(IDS[3], "Amigos", 1), Party(IDS[4], None, 1)
    seated = seat_by_group([uno, dos, tres, cuatro, cinco], {1: 4, 2: 4, 3: 3})
    assert seated[dos.guest_id] == 1
    assert seated[tres.guest_id] == seated[cuatro.guest_id] == 2
    assert cinco.guest_id in seated


def test_guardar_el_lugar_a_una_familia_no_parte_a_otras_dos():
    padre = Party(IDS[0], "Padres", 4, table=1)
    hija = Party(IDS[1], "Padres", 1)
    amigos = [Party(IDS[2], "Amigos", 2), Party(IDS[3], "Amigos", 2)]
    primos = [Party(IDS[4], "Primos", 1), Party(IDS[5], "Primos", 1)]
    seated = seat_by_group([padre, hija, *amigos, *primos], {1: 4, 2: 3})
    assert len(seated) == 5
    assert len({seated[p.guest_id] for p in amigos}) == 1
    assert len({seated[p.guest_id] for p in primos}) == 1
