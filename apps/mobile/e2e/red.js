// Maestro: RED=apagada o encendida
http.post("http://127.0.0.1:8099/prueba/red", { headers: { "Content-Type": "application/json" }, body: JSON.stringify({ online: RED === "encendida" }) });
