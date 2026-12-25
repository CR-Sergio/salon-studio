"""#126 · el broker devuelve al core cuántos pases lleva dibujados la imagen que manda."""
from app import outbound
from tests.test_sprint11 import approve, guest_core, pass_job


def test_el_pase_se_autoriza_con_los_pases_que_dibujo_el_core(channel, core, monkeypatch):
    state = guest_core(core, monkeypatch)
    approve(channel, "pase_listo")
    assert outbound.send_guest_pass({**pass_job(channel), "pass_party_size": 2}) == {"ok": True}
    assert [guest.get("pass_party_size") for _, guest in state["authorize"]] == [2]
