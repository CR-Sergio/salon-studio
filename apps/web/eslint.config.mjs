// Reglas que fallan solas si vuelven los huecos de la pasada en vivo del mapa de verificación (21/11/2026).
import jsxA11y from "eslint-plugin-jsx-a11y";
import tseslint from "typescript-eslint";

// Hueco 4: un botón sin texto visible ni aria-label solo tiene su title, que no es nombre accesible fiable
const hidden = (n) => n.type === "JSXElement" && n.openingElement.attributes.some((a) => a.name?.name === "aria-hidden");
const named = (n) => (n.type === "JSXText" && n.value.trim() !== "") || n.type === "JSXExpressionContainer" && n.expression.type !== "JSXEmptyExpression"
  || (n.type === "JSXElement" || n.type === "JSXFragment") && !hidden(n) && n.children.some(named);
const local = { rules: { "button-name": {
  meta: { type: "problem", messages: { name: "Botón sin nombre accesible: el title no basta; pon texto visible o aria-label." } },
  create: (ctx) => ({ JSXElement(node) {
    const open = node.openingElement;
    if (open.name.name !== "button") return;
    if (open.attributes.some((a) => a.type === "JSXSpreadAttribute" || /^aria-label/.test(a.name?.name ?? ""))) return;
    if (!node.children.some(named)) ctx.report({ node: open, messageId: "name" });
  } }),
} } };

const DATE_MSG = "Las fechas y horas salen en la zona del salón: usa dateTime/time/longDate de @/lib/format.";

export default tseslint.config(
  { ignores: [".next*/**", "node_modules/**", "test-results/**", "playwright-report/**", "next-env.d.ts"] },
  {
    files: ["**/*.{ts,tsx}"],
    languageOptions: { parser: tseslint.parser, parserOptions: { ecmaFeatures: { jsx: true } } },
    plugins: { "jsx-a11y": jsxA11y, local },
    rules: {
      ...jsxA11y.flatConfigs.recommended.rules,
      "local/button-name": "error",
      // Hueco 4: el texto de la etiqueta puede ir en un <span> dentro de otro (p. ej. /plataforma/ia)
      "jsx-a11y/label-has-associated-control": ["error", { depth: 3 }],
      // Hueco 3: el confirm() nativo no tiene nombre accesible y bloquea la página
      "no-alert": "error",
      "no-restricted-globals": ["error",
        { name: "confirm", message: "Usa useConfirm() de @/components/ConfirmDialog." },
        { name: "alert", message: "Muestra el aviso en la página." },
        { name: "prompt", message: "Usa un campo del formulario." }],
      // Hueco 2: nada que vea el usuario dice "UTC" ni usa la zona del navegador
      "no-restricted-syntax": ["error",
        { selector: "Literal[value=/\\bUTC\\b/]", message: "El usuario ve la hora del salón, nunca \"UTC\"." },
        { selector: "TemplateElement[value.raw=/\\bUTC\\b/]", message: "El usuario ve la hora del salón, nunca \"UTC\"." },
        { selector: "CallExpression[callee.property.name=/^toLocale(Date|Time)String$/]", message: DATE_MSG },
        { selector: "CallExpression[callee.property.name='toLocaleString'][callee.object.type='NewExpression'][callee.object.callee.name='Date']", message: DATE_MSG },
        { selector: "NewExpression[callee.object.name='Intl'][callee.property.name='DateTimeFormat']", message: DATE_MSG }],
    },
  },
  { files: ["lib/format.ts"], rules: { "no-restricted-syntax": "off" } }, // el único dueño del formato de fechas
  { files: ["e2e/**", "playwright.config.ts"], rules: { "no-restricted-syntax": "off", "no-alert": "off", "no-restricted-globals": "off" } },
);
