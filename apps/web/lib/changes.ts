// Lo que un formulario de edición manda en el PATCH. `opened` es el registro tal como se abrió:
// lo que no se tocó no viaja, así se conserva lo que otra persona (o el bot) guardó mientras tanto.
export function changedFields(values: Record<string, unknown>, opened: object) {
  const before = opened as Record<string, unknown>;
  return Object.fromEntries(Object.entries(values).filter(([k, v]) => String(v ?? "") !== String(before[k] ?? "")));
}
