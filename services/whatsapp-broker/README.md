# whatsapp-broker

Broker de WhatsApp (SRS §1.1). Recibirá `POST /api/v1/webhooks/whatsapp` (SRS §5) desde la Meta Cloud API y operará el bot RAG dual-role (SRS §3).
**Esqueleto**: se implementa en la Fase 3 (SRS §6, Sprints 9-11).

```bash
pip install -r requirements.txt && uvicorn app.main:app --port 8001
```
