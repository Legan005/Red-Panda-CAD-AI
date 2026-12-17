/* Red Panda CAD AI Assistant — Pestañas Multi-IA con Terminal Nativa ConPTY + Chat API */

const PROVIDER_SHORT_LABELS = {
  gemini: "Gemini",
  openai: "OpenAI",
  anthropic: "Claude",
  openrouter: "OpenRouter",
  local: "Local",
};

const CLI_TAB_META = {
  agy: {
    id: "agy",
    tabLabel: "Gemini",
    title: "Gemini (Antigravity CLI · Tu cuenta Google)",
    desc: "Usa tu suscripción de Google / Google AI Pro (ej. Gemini 4 Neon High) conectado a AutoCAD por MCP, sin API Key.",
    featured: true,
  },
  codex: {
    id: "codex",
    tabLabel: "ChatGPT",
    title: "ChatGPT (OpenAI Codex CLI)",
    desc: "Usa tu cuenta de ChatGPT Plus / Pro directamente conectado a tu AutoCAD abierto vía MCP.",
    featured: false,
  },
  claude: {
    id: "claude",
    tabLabel: "Claude",
    title: "Claude (Claude Code CLI)",
    desc: "Usa tu cuenta de Claude Pro / Max para proyectos complejos de AutoCAD vía MCP.",
    featured: false,
  },
  opencode: {
    id: "opencode",
    tabLabel: "OpenCode",
    title: "OpenCode (Modelos gratuitos y multi-IA)",
    desc: "Agente de código abierto con modelos gratuitos y soporte multi-proveedor conectado a AutoCAD.",
    featured: false,
  },
};

const CLI_MODEL_ACTIONS = {
  agy: {
    header: "MODELO · GEMINI",
    options: [
      {
        title: "Elegir modelo en vivo",
        cmd: "/model",
        desc: "Abre el menú oficial con todos los modelos de tu cuenta Google (Gemini 4 Neon, Pro, Flash) y su nivel de razonamiento.",
      },
      {
        title: "Modo y ajustes de Gemini",
        cmd: "/config",
        desc: "Configura el modo del agente y las preferencias de Antigravity CLI.",
      },
    ],
  },
  codex: {
    header: "MODELO · CHATGPT",
    options: [
      {
        title: "Elegir modelo en vivo",
        cmd: "/model",
        desc: "Abre el selector oficial de modelos y nivel de razonamiento de tu cuenta ChatGPT.",
      },
      {
        title: "Ver modelo y estado",
        cmd: "/status",
        desc: "Muestra el modelo activo, la sesión y los límites actuales.",
      },
    ],
  },
  claude: {
    header: "MODELO · CLAUDE",
    options: [
      {
        title: "Elegir modelo en vivo",
        cmd: "/model",
        desc: "Abre el menú oficial con los modelos disponibles en tu cuenta Claude.",
      },
      {
        title: "Cambiar a Claude Sonnet",
        cmd: "/model sonnet",
        desc: "Equilibrio rápido e inteligente para dibujo y automatización diaria.",
      },
      {
        title: "Cambiar a Claude Opus",
        cmd: "/model opus",
        desc: "Máxima capacidad para proyectos arquitectónicos y estructurales complejos.",
      },
      {
        title: "Cambiar a Claude Haiku",
        cmd: "/model haiku",
        desc: "Respuestas ultrarrápidas para ediciones ligeras y consultas.",
      },
    ],
  },
  opencode: {
    header: "MODELO · OPENCODE",
    options: [
      {
        title: "Elegir modelo en vivo",
        cmd: "/models",
        desc: "Abre la lista completa de modelos gratuitos y multi-proveedor en OpenCode.",
      },
      {
        title: "Ver estado actual",
        cmd: "/status",
        desc: "Muestra el proveedor y modelo activo en esta sesión.",
      },
    ],
  },
};

const CAD_QUICK_ACTIONS = [
  {
    title: "Usar bloques existentes del plano",
    desc: "Lee los bloques ya cargados en tu DWG (puertas, muebles, árboles, norte) para insertarlos.",
    prompt:
      "Llama a autocad_list_blocks para listar los bloques reutilizables que ya existen en mi dibujo actual de AutoCAD (puertas, mobiliario, vegetación, simbología y cajetines), agrúpalos de forma clara y dime cuáles puedo pedirte insertar en el plano.",
  },
  {
    title: "Rellenar pie de plano (cajetín)",
    desc: "Lee los atributos del pie de plano en el Layout activo o en todos los Layouts para actualizarlos.",
    prompt:
      "Llama a autocad_list_layouts y autocad_get_block_attributes (con layout_name='*') para leer los pies de plano/cajetines existentes en mi archivo, muéstrame sus etiquetas actuales (proyecto, fecha, escala, clave, revisión) y pregúntame qué datos nuevos deseas colocar en todos los Layouts.",
  },
  {
    title: "Revisar Layouts y presentaciones",
    desc: "Audita tus pestañas de presentación, tamaños de papel, viewports y pies de plano antes de plotear.",
    prompt:
      "Llama a autocad_list_layouts y autocad_get_block_attributes (con layout_name='*') para revisar todas las presentaciones de mi archivo de AutoCAD: dame un resumen claro de cada Layout, papel, cantidad de viewports y si falta algún dato en sus pies de plano.",
  },
  {
    title: "Cuantificar áreas y tabla",
    desc: "Lee los objetos cerrados seleccionados y dibuja un cuadro de áreas y perímetros.",
    prompt:
      "Lee los objetos seleccionados en mi dibujo actual de AutoCAD, calcula el área y perímetro real de cada polilínea o contorno cerrado y dibuja junto a ellos un cuadro resumen profesional con totales en la capa A-TABLAS.",
  },
  {
    title: "Estandarizar capas del plano",
    desc: "Crea y organiza capas arquitectónicas estándar (muros, puertas, ejes, cotas, texto).",
    prompt:
      "Revisa las capas existentes en mi plano actual de AutoCAD y crea las capas arquitectónicas estándar faltantes (A-MUROS, A-PUERTAS, A-VENTANAS, A-MOBILIARIO, A-EJES, A-COTAS, A-TEXTOS, S-ESTRUCTURA) con colores y tipos de línea profesionales sin borrar nada existente.",
  },
  {
    title: "Revisar plano visualmente",
    desc: "Captura la vista actual de AutoCAD y señala errores, textos encimados o cotas faltantes.",
    prompt:
      "Toma una captura visual de mi vista actual de AutoCAD, revisa el dibujo como arquitecto senior y dame una lista clara de errores detectados (textos encimados, cotas faltantes, capas desordenadas o detalles incompletos) con sugerencias para corregirlos.",
  },
  {
    title: "Limpiar y purgar plano",
    desc: "Limpia bloques, capas y estilos sin usar para aligerar el archivo DWG de forma segura.",
    prompt:
      "Primero haz un respaldo rápido de mi dibujo actual en AutoCAD y después ejecuta una limpieza segura (PURGE de elementos no utilizados sin borrar objetos visibles en el plano) e infórmame qué se limpió.",
  },
  {
    title: "Levantar muros a 3D",
    desc: "Extruye los contornos cerrados seleccionados a 2.80 m de altura en la capa A-3D.",
    prompt:
      "Inspecciona los objetos cerrados que tengo seleccionados en AutoCAD y extrúyelos en 3D a una altura de 2.80 metros en la capa A-3D manteniendo limpio el dibujo.",
  },
];

const CLI_TAB_META_EN = {
  agy: {
    title: "Gemini (Antigravity CLI · Your Google account)",
    desc: "Use your Google / Google AI Pro subscription (e.g. Gemini 4 Neon High) connected to AutoCAD via MCP, no API Key needed.",
  },
  codex: {
    title: "ChatGPT (OpenAI Codex CLI)",
    desc: "Use your ChatGPT Plus / Pro account directly connected to your open AutoCAD drawing via MCP.",
  },
  claude: {
    title: "Claude (Claude Code CLI)",
    desc: "Use your Claude Pro / Max account for complex AutoCAD architectural & structural work via MCP.",
  },
  opencode: {
    title: "OpenCode (Free & multi-AI models)",
    desc: "Open-source agent with free models and multi-provider support connected to AutoCAD.",
  },
};

const CLI_MODEL_ACTIONS_EN = {
  agy: {
    header: "MODEL · GEMINI",
    options: [
      { title: "Choose model live", cmd: "/model", desc: "Open the official selector for all models in your Google account (Gemini 4 Neon, Pro, Flash) and reasoning level." },
      { title: "Gemini mode & settings", cmd: "/config", desc: "Configure agent mode and Antigravity CLI preferences." },
    ],
  },
  codex: {
    header: "MODEL · CHATGPT",
    options: [
      { title: "Choose model live", cmd: "/model", desc: "Open the official model and reasoning selector for your ChatGPT account." },
      { title: "View model & status", cmd: "/status", desc: "Show active model, session, and current usage limits." },
    ],
  },
  claude: {
    header: "MODEL · CLAUDE",
    options: [
      { title: "Choose model live", cmd: "/model", desc: "Open the official menu with available models on your Claude account." },
      { title: "Switch to Claude Sonnet", cmd: "/model sonnet", desc: "Fast, smart balance for daily drafting and CAD automation." },
      { title: "Switch to Claude Opus", cmd: "/model opus", desc: "Maximum reasoning for complex architectural and structural projects." },
      { title: "Switch to Claude Haiku", cmd: "/model haiku", desc: "Ultra-fast responses for quick edits and questions." },
    ],
  },
  opencode: {
    header: "MODEL · OPENCODE",
    options: [
      { title: "Choose model live", cmd: "/models", desc: "Open the full list of free and multi-provider models in OpenCode." },
      { title: "View current status", cmd: "/status", desc: "Show the active provider and model in this session." },
    ],
  },
};

const CAD_QUICK_ACTIONS_EN = [
  {
    title: "Use existing drawing blocks",
    desc: "List blocks already loaded in your DWG (doors, furniture, trees, north) to reuse them.",
    prompt: "Call autocad_list_blocks to list reusable blocks already in my open AutoCAD drawing (doors, furniture, vegetation, symbols, title blocks), group them clearly, and tell me which ones I can ask you to insert.",
  },
  {
    title: "Fill title block attributes",
    desc: "Read title block attributes on the active Layout or across all Layouts to update them.",
    prompt: "Call autocad_list_layouts and autocad_get_block_attributes (with layout_name='*') to read existing title blocks in my drawing, show me their current tags (project, date, scale, sheet, revision), and ask what new values I want across all Layouts.",
  },
  {
    title: "Audit Layouts & sheets",
    desc: "Inspect your presentation tabs, paper sizes, viewports, and title blocks before plotting.",
    prompt: "Call autocad_list_layouts and autocad_get_block_attributes (with layout_name='*') to audit every Layout in my AutoCAD file: give me a clear summary of each sheet, paper size, viewport count, and any missing title block fields.",
  },
  {
    title: "Quantify areas & schedule table",
    desc: "Read selected closed shapes and draw a clean area & perimeter schedule table.",
    prompt: "Read the selected objects in my open AutoCAD drawing, calculate the exact area and perimeter of each closed polyline/region, and draw a professional summary table with totals on layer A-TABLES next to them.",
  },
  {
    title: "Standardize drawing layers",
    desc: "Create and organize standard architectural layers (walls, doors, grids, dimensions, text).",
    prompt: "Review existing layers in my open AutoCAD drawing and create any missing standard architectural layers (A-WALL, A-DOOR, A-GLAZ, A-FURN, A-GRID, A-DIMS, A-TEXT, S-STRUCT) with professional colors and linetypes without deleting anything.",
  },
  {
    title: "Visually inspect drawing",
    desc: "Capture the current AutoCAD view and flag issues, overlapping text, or missing dimensions.",
    prompt: "Capture a visual screenshot of my current AutoCAD view, review the drawing as a senior architect, and give me a clear list of detected issues (overlapping text, missing dimensions, messy layers, or incomplete details) with suggestions to fix them.",
  },
  {
    title: "Clean & purge drawing",
    desc: "Safely back up and purge unused blocks, layers, and styles to lighten the DWG.",
    prompt: "First create a quick backup of my active AutoCAD drawing, then run a safe PURGE of unused definitions without touching visible objects and tell me what was cleaned.",
  },
  {
    title: "Extrude walls to 3D",
    desc: "Extrude selected closed contours to 2.80 m height on layer A-3D.",
    prompt: "Inspect the closed objects currently selected in AutoCAD and extrude them into 3D solids at 2.80 m height on layer A-3D while keeping the drawing clean.",
  },
];

const CHAT_SUGGESTIONS_BY_LANG = {
  es: [
    "Dibuja una habitación rectangular de 4.0 x 3.5 metros con muros de 0.15 m de espesor, ejes, cotas y un vano de puerta de 0.90 m en el muro inferior.",
    "Crea un conjunto de capas arquitectónicas estándar (A-MUROS, A-PUERTAS, A-VENTANAS, A-MOBILIARIO, A-EJES, A-COTAS) con colores organizados.",
    "Extruye en 3D los objetos cerrados que tengo seleccionados a una altura de 2.80 metros en la capa A-3D.",
    "Revisa mi dibujo actual en AutoCAD: dime qué unidades, capa activa, capas principales y objetos seleccionados detectas.",
  ],
  en: [
    "Draw a rectangular 4.0 x 3.5 meter bedroom with 0.15 m walls, structural grids, dimensions, and a 0.90 m door opening on the bottom wall.",
    "Create a clean set of standard architectural layers (A-WALL, A-DOOR, A-GLAZ, A-FURN, A-GRID, A-DIMS) with organized colors.",
    "Extrude the selected closed objects into 3D solids at 2.80 meters height on layer A-3D.",
    "Inspect my open AutoCAD drawing: tell me the units, active layer, key layers, and currently selected objects.",
  ],
};

const I18N = {
  es: {
    backup_header: "RESPALDOS RÁPIDOS (.DWG)",
    backup_now_title: "Crear respaldo ahora",
    backup_now_desc: "Guarda una copia con fecha y hora sin modificar tu plano abierto.",
    backup_open_title: "Abrir carpeta de respaldos",
    backup_open_desc: "Abre en el Explorador tus copias guardadas para recuperar cualquiera.",
    btn_backup: "Respaldo",
    btn_undo: "Deshacer",
    welcome_subtitle: "Elige tu IA para AutoCAD: todas se conectan automáticamente a tu dibujo abierto (lectura de capas, geometría, AutoLISP ejecutivo y vista en pantalla).",
    changelog_heading: "Novedades · Bloques, Layouts, Pies de plano y Diagnóstico",
    changelog_items: `
      <li><strong>Tus propios bloques del plano:</strong> usa <strong>⚡ Acciones → Usar bloques existentes</strong> o dile <em>«lista mis bloques e inserta puertas/muebles»</em>. Sirve para reutilizar la librería de tu propio <code>.dwg</code> sin redibujar mobiliario desde cero.</li>
      <li><strong>Simbología arquitectónica ejecutiva:</strong> pídele puertas con abatimiento, ventanas con cancelería, niveles (<code>N.P.T.</code>), Norte o marcas de corte. Sirve para dibujar plantas y detalles con calidad profesional al instante.</li>
      <li><strong>Layouts y Pies de plano (cajetines):</strong> usa <strong>⚡ Acciones → Rellenar pie de plano</strong> o pídele <em>«actualiza proyecto, fecha y escala en todos mis Layouts»</em>. Sirve para llenar todos tus cajetines en segundos y revisar presentaciones antes de plotear.</li>
      <li><strong>Menú Respaldo ▾ y Diagnóstico rápido:</strong> pulsa <strong>Respaldo ▾</strong> arriba para guardar copias <code>.dwg</code> o abrir la carpeta de respaldos, y usa <strong>⚙️ → Diagnóstico rápido</strong> para comprobar en 1 clic que AutoCAD y tu IA están conectados.</li>`,
    tips_title: "Cómo funciona",
    tips_items: `
      <li><strong>1. Instalación rápida (sin API Key):</strong> elige tu IA arriba. Para <em>Gemini</em> con tu cuenta de Google, solo descarga <strong>Google Antigravity</strong> con 1 clic e inicia sesión. Para <em>ChatGPT</em> o <em>Claude</em>, pulsa <em>Instalar aquí</em> y entra con tu cuenta.</li>
      <li><strong>2. Cómo usarlo:</strong> abre tu plano en AutoCAD (verás el punto verde arriba) y pídele en español o inglés lo que quieras dibujar, detallar o revisar.</li>
      <li><strong>3. Modo automático:</strong> deja activo <strong>Permisos: Sin preguntar</strong> abajo para que trabaje solo sin interrumpirte. Si algo no te convence, usa el botón <strong>Deshacer</strong>.</li>
      <li><strong>4. Herramientas extra:</strong> usa <strong>Vista CAD</strong> para que la IA vea tu pantalla, pega imágenes con <code>Ctrl+V</code>, guarda los estándares de tu despacho en <strong>Notas</strong> o usa <strong>Chat API</strong> si prefieres claves API u Ollama sin internet.</li>`,
    opensource_desc: "Proyecto Open Source gratuito y de código abierto (Licencia MIT), creado para arquitectos e ingenieros.",
    github_btn: "Ver en GitHub · Actualizaciones y comentarios",
    cli_restart: "↻ Reiniciar",
    cli_stop: "■ Cerrar",
    cli_recheck: "Ya lo instalé · Verificar",
    btn_cad_view: "Vista CAD",
    btn_image_file: "Imagen / Archivo...",
    actions_header: "ACCIONES RÁPIDAS CAD",
    actions_cli_footer: "Envía la orden profesional lista a tu IA sobre el plano abierto.",
    actions_api_footer: "Prepara la instrucción experta para tu dibujo abierto.",
    btn_actions: "Acciones",
    model_cli_footer: "Cambia de modelo en vivo sin perder tu conversación actual.",
    model_api_footer: "Puedes cargar más modelos desde Configuración (⚙️).",
    btn_model: "Modelo",
    perm_header: "PERMISOS DE TU IA",
    perm_auto_title: "Todo sin preguntar",
    perm_auto_desc: "Corre comandos, dibuja en AutoCAD y edita archivos sin pedirte permiso.",
    perm_ask_title: "Preguntar antes",
    perm_ask_desc: "Te pide permiso antes de correr comandos o editar archivos.",
    perm_footer: "Al cambiarlo, tu IA se reinicia y sigue con la misma plática.",
    perm_prefix: "Permisos:",
    perm_val_auto: "Sin preguntar",
    perm_val_ask: "Preguntar",
    btn_new_chat: "+ Nuevo chat",
    btn_new_short: "+ Nuevo",
    chat_api_title: "Chat con API Key / Local",
    chat_api_desc: "Usa Gemini, OpenAI, Claude, OpenRouter u Ollama local con historial SQLite y auto-verificación visual.",
    sug_0_title: "Dibujar espacio 2D",
    sug_0_sub: "Habitación 4 × 3.5 m con muros y cotas",
    sug_1_title: "Capas estándar",
    sug_1_sub: "Muros, puertas, ejes y cotas",
    sug_2_title: "Modelar en 3D",
    sug_2_sub: "Extruir selección a 2.80 m",
    sug_3_title: "Revisar mi dibujo",
    sug_3_sub: "Unidades, capas y selección",
    prompt_placeholder: "Escribe tu petición para AutoCAD (o pega una captura con Ctrl+V)...",
    btn_attach: "Adjuntar",
    lbl_auto_verify: "Auto-verificar",
    lbl_preview: "Vista previa",
    drawer_title: "Conversaciones",
    drawer_sub: "Guardadas en tu equipo (Chat API)",
    drop_title: "Suelta tus archivos aquí",
    drop_sub: "Imágenes, PDFs, Excel, Word o planos .DWG / .DXF",
    notes_title: "Notas de tu despacho",
    notes_sub: "Estándares fijos que todas tus IAs leerán automáticamente.",
    notes_placeholder: "Escribe tus unidades, capas, especificaciones de concreto, estilos de cota...",
    notes_synced: "Sincronizado con Gemini, ChatGPT, Claude, OpenCode y Chat API:",
    btn_cancel: "Cancelar",
    btn_save_notes: "Guardar notas",
    settings_title: "Configuración · Chat API y MCP",
    settings_sub: "Configura tus API Keys, idioma o actualiza el servidor MCP de AutoCAD.",
    settings_lang_label: "Idioma / Language",
    mcp_title: "Servidor MCP de AutoCAD (<code>autocad-ia</code>)",
    mcp_checking: "Verificando registro MCP...",
    btn_configure_mcp: "Conectar / Actualizar MCP de AutoCAD",
    btn_run_diagnostics: "Ejecutar diagnóstico rápido (AutoCAD + IA)",
    settings_provider_label: "Proveedor para pestaña «Chat API»",
    settings_base_url: "URL del servidor local",
    btn_show: "Ver",
    btn_hide: "Ocultar",
    btn_test_conn: "Probar conexión y cargar modelos",
    settings_model_label: "Modelo activo en Chat API",
    storage_saved_in: "Guardado localmente en:",
    btn_save_changes: "Guardar cambios",
    badge_active: "Activa",
    badge_ready: "Listo · Sin API Key",
    badge_install: "Instalar",
    welcome_api_title: "Chat API (API Keys / Ollama Local)",
    welcome_api_desc: "Usa claves API de Gemini, OpenAI, Claude, OpenRouter o modelos locales Ollama con historial SQLite y vista previa.",
    mcp_connected: "Conectado",
    mcp_pending: "Pendiente",
    mcp_pending_desc: "Pulsa el botón para conectar tus agentes (Gemini, Claude, ChatGPT, OpenCode) a AutoCAD.",
    mcp_registered_in: "Registrado en",
  },
  en: {
    backup_header: "QUICK BACKUPS (.DWG)",
    backup_now_title: "Create backup now",
    backup_now_desc: "Saves a timestamped copy without modifying your open drawing.",
    backup_open_title: "Open backups folder",
    backup_open_desc: "Opens your saved backups in File Explorer to restore any version.",
    btn_backup: "Backup",
    btn_undo: "Undo",
    welcome_subtitle: "Choose your AutoCAD AI: every agent connects automatically to your open drawing (layers, geometry, executive AutoLISP, and live viewport capture).",
    changelog_heading: "What's new · Blocks, Layouts, Title Blocks & Diagnostics",
    changelog_items: `
      <li><strong>Reuse your own drawing blocks:</strong> use <strong>⚡ Actions → Use existing drawing blocks</strong> or ask <em>"list my blocks and insert doors/furniture"</em> to reuse symbols from your <code>.dwg</code> without redrawing from scratch.</li>
      <li><strong>Executive architectural symbols:</strong> ask for swing doors, detailed windows, level marks (<code>F.F.L.</code>), North arrows, or section marks for clean professional plans in seconds.</li>
      <li><strong>Layouts & Title Blocks:</strong> use <strong>⚡ Actions → Fill title block attributes</strong> or ask <em>"update project, date, and scale across all Layouts"</em> to batch-update every sheet before plotting.</li>
      <li><strong>Backup ▾ menu & Quick Diagnostics:</strong> click <strong>Backup ▾</strong> above to snapshot <code>.dwg</code> copies or open the backups folder, and run <strong>⚙️ → Quick Diagnostics</strong> to verify AutoCAD and AI health in 1 click.</li>`,
    tips_title: "How it works",
    tips_items: `
      <li><strong>1. Fast setup (no API Key needed):</strong> pick your AI above. For <em>Gemini</em> with your Google account, download <strong>Google Antigravity</strong> in 1 click and sign in. For <em>ChatGPT</em> or <em>Claude</em>, click <em>Install here</em> and log in.</li>
      <li><strong>2. How to use it:</strong> open any drawing in AutoCAD (green dot at the top) and ask in English or Spanish to draft, detail, or review your plan.</li>
      <li><strong>3. Autonomous mode:</strong> keep <strong>Permissions: Auto</strong> active below so the AI works continuously without interrupting you. Use <strong>Undo</strong> anytime to revert.</li>
      <li><strong>4. Extra tools:</strong> use <strong>CAD View</strong> so the AI sees your screen, paste images with <code>Ctrl+V</code>, save office standards in <strong>Notes</strong>, or use <strong>Chat API</strong> for API Keys / local Ollama.</li>`,
    opensource_desc: "Free, community-driven Open Source project (MIT License), built for architects and engineers.",
    github_btn: "View on GitHub · Updates & feedback",
    cli_restart: "↻ Restart",
    cli_stop: "■ Close",
    cli_recheck: "Installed · Recheck",
    btn_cad_view: "CAD View",
    btn_image_file: "Image / File...",
    actions_header: "QUICK CAD ACTIONS",
    actions_cli_footer: "Sends a ready-made architectural prompt directly to your AI.",
    actions_api_footer: "Prepares an expert prompt for your open AutoCAD drawing.",
    btn_actions: "Actions",
    model_cli_footer: "Switch models live without losing your current conversation.",
    model_api_footer: "Load more models anytime from Settings (⚙️).",
    btn_model: "Model",
    perm_header: "AI PERMISSIONS",
    perm_auto_title: "Autonomous (no prompts)",
    perm_auto_desc: "Runs commands, draws in AutoCAD, and edits files automatically.",
    perm_ask_title: "Ask before acting",
    perm_ask_desc: "Asks for confirmation before running commands or editing files.",
    perm_footer: "Changing this restarts the AI while keeping your current chat.",
    perm_prefix: "Permissions:",
    perm_val_auto: "Auto",
    perm_val_ask: "Ask",
    btn_new_chat: "+ New chat",
    btn_new_short: "+ New",
    chat_api_title: "Chat API / Local Models",
    chat_api_desc: "Use Gemini, OpenAI, Claude, OpenRouter, or local Ollama with SQLite history and visual self-verification.",
    sug_0_title: "Draft 2D room",
    sug_0_sub: "4 × 3.5 m room with walls & dims",
    sug_1_title: "Standard layers",
    sug_1_sub: "Walls, doors, grids & dimensions",
    sug_2_title: "3D extrude",
    sug_2_sub: "Extrude selection to 2.80 m",
    sug_3_title: "Inspect drawing",
    sug_3_sub: "Units, layers & current selection",
    prompt_placeholder: "Describe what to draw or review in AutoCAD (or paste a screenshot with Ctrl+V)...",
    btn_attach: "Attach",
    lbl_auto_verify: "Auto-verify",
    lbl_preview: "Preview code",
    drawer_title: "Conversations",
    drawer_sub: "Saved locally on your PC (Chat API)",
    drop_title: "Drop your files here",
    drop_sub: "Images, PDFs, Excel, Word, or .DWG / .DXF drawings",
    notes_title: "Studio Notes",
    notes_sub: "Fixed office standards automatically read by every AI.",
    notes_placeholder: "Write your units, layer standards, concrete specs, dimension styles...",
    notes_synced: "Synced with Gemini, ChatGPT, Claude, OpenCode, and Chat API:",
    btn_cancel: "Cancel",
    btn_save_notes: "Save notes",
    settings_title: "Settings · Chat API & MCP",
    settings_sub: "Configure your API Keys, language, or update the AutoCAD MCP server.",
    settings_lang_label: "Language / Idioma",
    mcp_title: "AutoCAD MCP Server (<code>autocad-ia</code>)",
    mcp_checking: "Checking MCP registration...",
    btn_configure_mcp: "Connect / Refresh AutoCAD MCP",
    btn_run_diagnostics: "Run Quick Diagnostics (AutoCAD + AI)",
    settings_provider_label: "Provider for «Chat API» tab",
    settings_base_url: "Local server URL",
    btn_show: "Show",
    btn_hide: "Hide",
    btn_test_conn: "Test connection & load models",
    settings_model_label: "Active model in Chat API",
    storage_saved_in: "Stored locally at:",
    btn_save_changes: "Save changes",
    badge_active: "Active",
    badge_ready: "Ready · No API Key",
    badge_install: "Install",
    welcome_api_title: "Chat API (API Keys / Local Ollama)",
    welcome_api_desc: "Use Gemini, OpenAI, Claude, OpenRouter API Keys or local Ollama models with SQLite history and code preview.",
    mcp_connected: "Connected",
    mcp_pending: "Pending",
    mcp_pending_desc: "Click below to connect your agents (Gemini, Claude, ChatGPT, OpenCode) to AutoCAD.",
    mcp_registered_in: "Registered in",
  },
};

const SPARKLE_SVG = `<img src="assets/red_panda.svg" alt="Red Panda" class="ai-avatar-img" />`;

const state = {
  language: "es",
  githubRepoUrl: "",
  config: null,
  catalog: [],
  conversations: [],
  currentConversationId: null,
  messages: [],
  pendingAttachments: [],
  isSending: false,
  cadStatus: null,
  bboxByMsgId: {},
  stepsByMsgId: {},
  draftProvider: "gemini",
  draftModelsByProvider: {},
  // Multi-IA tabs & embedded ConPTY terminals
  activeTab: "welcome", // "welcome", "agy", "codex", "claude", "opencode", "chat_api"
  wsPort: 0,
  agentStatus: null,
  ptyAlive: {},
  terminals: {}, // cli_id -> { term, fitAddon, ws, paneEl }
  lastPtyActivityMs: 0,
};

const el = {};

function cacheElements() {
  el.aiTabs = document.getElementById("ai-tabs");
  el.btnUpdateBadge = document.getElementById("btn-update-badge");
  el.btnHome = document.getElementById("btn-home");
  el.btnNotes = document.getElementById("btn-notes");
  el.btnPin = document.getElementById("btn-pin");
  el.btnSettings = document.getElementById("btn-settings");

  el.cadStatusGroup = document.getElementById("cad-status-group");
  el.cadDot = document.getElementById("cad-dot");
  el.cadStatusText = document.getElementById("cad-status-text");
  el.btnRefreshCad = document.getElementById("btn-refresh-cad");
  el.backupPopoverWrap = document.getElementById("backup-popover-wrap");
  el.backupPopover = document.getElementById("backup-popover");
  el.btnBackupCad = document.getElementById("btn-backup-cad");
  el.btnBackupNow = document.getElementById("btn-backup-now");
  el.btnOpenBackups = document.getElementById("btn-open-backups");
  el.btnUndoCad = document.getElementById("btn-undo-cad");

  // Vistas principales
  el.viewWelcome = document.getElementById("view-welcome");
  el.welcomeAiGrid = document.getElementById("welcome-ai-grid");
  el.btnLangEs = document.getElementById("btn-lang-es");
  el.btnLangEn = document.getElementById("btn-lang-en");
  el.btnSettingsLangEs = document.getElementById("btn-settings-lang-es");
  el.btnSettingsLangEn = document.getElementById("btn-settings-lang-en");
  el.btnWelcomeGithub = document.getElementById("btn-welcome-github");
  el.welcomeVersionText = document.getElementById("welcome-version-text");
  el.viewCli = document.getElementById("view-cli");
  el.viewChatApi = document.getElementById("view-chat-api");

  // Controles de la vista CLI embebida
  el.cliSessionDot = document.getElementById("cli-session-dot");
  el.cliSessionTitle = document.getElementById("cli-session-title");
  el.cliMcpPill = document.getElementById("cli-mcp-pill");
  el.btnCliRestart = document.getElementById("btn-cli-restart");
  el.btnCliStop = document.getElementById("btn-cli-stop");
  el.cliNotInstalled = document.getElementById("cli-not-installed");
  el.installCliName = document.getElementById("install-cli-name");
  el.installCliDesc = document.getElementById("install-cli-desc");
  el.installCliCmd = document.getElementById("install-cli-cmd");
  el.btnCliInstallHere = document.getElementById("btn-cli-install-here");
  el.btnCliCopyInstall = document.getElementById("btn-cli-copy-install");
  el.btnCliRecheck = document.getElementById("btn-cli-recheck");
  el.installCliHelp = document.getElementById("install-cli-help");
  el.cliTerminalsHost = document.getElementById("cli-terminals-host");
  el.btnCliCapture = document.getElementById("btn-cli-capture");
  el.btnCliAttach = document.getElementById("btn-cli-attach");
  el.btnCliMcpSync = document.getElementById("btn-cli-mcp-sync");
  el.btnCliNew = document.getElementById("btn-cli-new");
  el.cliActionsPopoverWrap = document.getElementById("cli-actions-popover-wrap");
  el.cliActionsPopover = document.getElementById("cli-actions-popover");
  el.cliActionsOptions = document.getElementById("cli-actions-options");
  el.btnCliActions = document.getElementById("btn-cli-actions");
  el.cliModelPopoverWrap = document.getElementById("cli-model-popover-wrap");
  el.cliModelPopover = document.getElementById("cli-model-popover");
  el.cliModelPopoverHeader = document.getElementById("cli-model-popover-header");
  el.cliModelOptions = document.getElementById("cli-model-options");
  el.btnCliModel = document.getElementById("btn-cli-model");
  el.permPopoverWrap = document.getElementById("perm-popover-wrap");
  el.permPopover = document.getElementById("perm-popover");
  el.btnCliPermissions = document.getElementById("btn-cli-permissions");
  el.cliPermLabel = document.getElementById("cli-perm-label");
  el.btnPermAuto = document.getElementById("btn-perm-auto");
  el.btnPermAsk = document.getElementById("btn-perm-ask");
  el.checkPermAuto = document.getElementById("check-perm-auto");
  el.checkPermAsk = document.getElementById("check-perm-ask");

  // Controles de Chat API
  el.btnHistory = document.getElementById("btn-history");
  el.btnNewChat = document.getElementById("btn-new-chat");
  el.btnDrawerNewChat = document.getElementById("btn-drawer-new-chat");
  el.btnCloseDrawer = document.getElementById("btn-close-drawer");
  el.providerDot = document.getElementById("active-provider-dot");
  el.liveModelSelect = document.getElementById("live-model-select");
  el.drawerBackdrop = document.getElementById("drawer-backdrop");
  el.historyDrawer = document.getElementById("history-drawer");
  el.conversationList = document.getElementById("conversation-list");
  el.chatContainer = document.getElementById("chat-container");
  el.emptyState = document.getElementById("empty-state");
  el.messagesList = document.getElementById("messages-list");
  el.pendingAttachments = document.getElementById("pending-attachments");
  el.promptInput = document.getElementById("prompt-input");
  el.btnAttach = document.getElementById("btn-attach");
  el.btnCaptureCad = document.getElementById("btn-capture-cad");
  el.apiActionsPopoverWrap = document.getElementById("api-actions-popover-wrap");
  el.apiActionsPopover = document.getElementById("api-actions-popover");
  el.apiActionsOptions = document.getElementById("api-actions-options");
  el.btnApiActions = document.getElementById("btn-api-actions");
  el.chkAgentVerify = document.getElementById("chk-agent-verify");
  el.verifyPill = document.getElementById("verify-pill");
  el.chkPreviewMode = document.getElementById("chk-preview-mode");
  el.previewPill = document.getElementById("preview-pill");
  el.apiModelPopoverWrap = document.getElementById("api-model-popover-wrap");
  el.apiModelPopover = document.getElementById("api-model-popover");
  el.apiModelPopoverHeader = document.getElementById("api-model-popover-header");
  el.apiModelOptions = document.getElementById("api-model-options");
  el.btnApiModel = document.getElementById("btn-api-model");
  el.apiModelLabel = document.getElementById("api-model-label");
  el.btnSend = document.getElementById("btn-send");

  el.dropOverlay = document.getElementById("drop-overlay");
  el.toast = document.getElementById("toast");

  // Notas del despacho
  el.notesModal = document.getElementById("notes-modal");
  el.btnCloseNotes = document.getElementById("btn-close-notes");
  el.btnCancelNotes = document.getElementById("btn-cancel-notes");
  el.btnSaveNotes = document.getElementById("btn-save-notes");
  el.notesTextarea = document.getElementById("notes-textarea");
  el.notesPathLabel = document.getElementById("notes-path-label");

  // Configuración (API + MCP)
  el.settingsModal = document.getElementById("settings-modal");
  el.settingsTitle = document.getElementById("settings-title");
  el.btnCloseSettings = document.getElementById("btn-close-settings");
  el.btnCancelSettings = document.getElementById("btn-cancel-settings");
  el.btnSaveSettings = document.getElementById("btn-save-settings");
  el.mcpStatusDesc = document.getElementById("mcp-status-desc");
  el.mcpBadge = document.getElementById("mcp-badge");
  el.btnConfigureMcp = document.getElementById("btn-configure-mcp");
  el.btnRunDiagnostics = document.getElementById("btn-run-diagnostics");
  el.diagnosticsResults = document.getElementById("diagnostics-results");
  el.providerCards = document.getElementById("provider-cards");
  el.providerHelp = document.getElementById("provider-help");
  el.fieldBaseUrl = document.getElementById("field-base-url");
  el.inputBaseUrl = document.getElementById("input-base-url");
  el.fieldApiKey = document.getElementById("field-api-key");
  el.labelApiKey = document.getElementById("label-api-key");
  el.inputApiKey = document.getElementById("input-api-key");
  el.btnToggleKey = document.getElementById("btn-toggle-key");
  el.btnTestConnection = document.getElementById("btn-test-connection");
  el.testStatus = document.getElementById("test-status");
  el.settingsModelSelect = document.getElementById("settings-model-select");
  el.appVersionLabel = document.getElementById("app-version-label");
  el.appdataPathLabel = document.getElementById("appdata-path-label");
}

/* ================= CLIENTE HTTP LOCAL CON TIMEOUT ================= */
async function apiGet(path, timeoutMs = 12000) {
  const ctrl = new AbortController();
  const tid = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    const resp = await fetch(path, { method: "GET", cache: "no-store", signal: ctrl.signal });
    const data = await resp.json();
    if (!resp.ok) throw new Error(data.error || `HTTP ${resp.status}`);
    return data;
  } finally {
    clearTimeout(tid);
  }
}

async function apiPost(path, payload = {}, timeoutMs = 60000) {
  const ctrl = new AbortController();
  const tid = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    const resp = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      cache: "no-store",
      signal: ctrl.signal,
    });
    const data = await resp.json();
    if (!resp.ok) throw new Error(data.error || `HTTP ${resp.status}`);
    return data;
  } finally {
    clearTimeout(tid);
  }
}

let toastTimer = null;
function showToast(message, type = "") {
  if (!message) return;
  el.toast.textContent = message;
  el.toast.className = `toast ${type}`.trim();
  clearTimeout(toastTimer);
  const duration = type === "err" ? 6500 : 3400;
  toastTimer = setTimeout(() => {
    el.toast.classList.add("hidden");
  }, duration);
}

/* ================= MARKDOWN LIGERO Y SEGURO ================= */
function escapeHtml(text) {
  return String(text || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function formatInlineMarkdown(escapedLine) {
  return escapedLine
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/(^|[^*])\*([^*]+)\*/g, "$1<em>$2</em>");
}

function renderMarkdownSafe(rawText) {
  const lines = String(rawText || "").replace(/\r\n/g, "\n").split("\n");
  const out = [];
  let inUl = false;
  let inOl = false;

  const closeLists = () => {
    if (inUl) { out.push("</ul>"); inUl = false; }
    if (inOl) { out.push("</ol>"); inOl = false; }
  };

  for (const rawLine of lines) {
    const trimmed = rawLine.trim();
    if (!trimmed) { closeLists(); continue; }
    const headingMatch = trimmed.match(/^(#{1,4})\s+(.+)$/);
    if (headingMatch) {
      closeLists();
      out.push(`<h4>${formatInlineMarkdown(escapeHtml(headingMatch[2]))}</h4>`);
      continue;
    }
    const ulMatch = trimmed.match(/^[-*•]\s+(.+)$/);
    if (ulMatch) {
      if (inOl) { out.push("</ol>"); inOl = false; }
      if (!inUl) { out.push("<ul>"); inUl = true; }
      out.push(`<li>${formatInlineMarkdown(escapeHtml(ulMatch[1]))}</li>`);
      continue;
    }
    const olMatch = trimmed.match(/^\d+\.\s+(.+)$/);
    if (olMatch) {
      if (inUl) { out.push("</ul>"); inUl = false; }
      if (!inOl) { out.push("<ol>"); inOl = true; }
      out.push(`<li>${formatInlineMarkdown(escapeHtml(olMatch[1]))}</li>`);
      continue;
    }
    closeLists();
    out.push(`<p>${formatInlineMarkdown(escapeHtml(trimmed))}</p>`);
  }
  closeLists();
  return out.join("") || `<p>${escapeHtml(rawText)}</p>`;
}

/* ================= INTERNACIONALIZACIÓN (ES / EN) ================= */
function getLang() {
  return state.language === "en" ? "en" : "es";
}

function t(key) {
  const dict = I18N[getLang()] || I18N.es;
  return dict[key] !== undefined ? dict[key] : (I18N.es[key] || key);
}

function getLocalizedCliMeta(cliId) {
  const base = CLI_TAB_META[cliId];
  if (!base) return null;
  if (getLang() === "en" && CLI_TAB_META_EN[cliId]) {
    return { ...base, ...CLI_TAB_META_EN[cliId] };
  }
  return base;
}

function applyLanguageToUI(lang) {
  const clean = lang === "en" ? "en" : "es";
  state.language = clean;
  document.documentElement.lang = clean;

  document.querySelectorAll("[data-i18n]").forEach((node) => {
    const k = node.getAttribute("data-i18n");
    if (k) node.textContent = t(k);
  });
  document.querySelectorAll("[data-i18n-html]").forEach((node) => {
    const k = node.getAttribute("data-i18n-html");
    if (k) node.innerHTML = t(k);
  });
  document.querySelectorAll("[data-i18n-placeholder]").forEach((node) => {
    const k = node.getAttribute("data-i18n-placeholder");
    if (k) node.setAttribute("placeholder", t(k));
  });

  // Actualizar sugerencias de Chat API según idioma
  const sugPrompts = CHAT_SUGGESTIONS_BY_LANG[clean] || CHAT_SUGGESTIONS_BY_LANG.es;
  document.querySelectorAll(".suggestion-card[data-sug]").forEach((card) => {
    const idx = Number(card.getAttribute("data-sug"));
    if (sugPrompts[idx]) card.dataset.prompt = sugPrompts[idx];
  });

  // Sincronizar botones activos ES / EN en Bienvenida y Configuración
  for (const [esBtn, enBtn] of [
    [el.btnLangEs, el.btnLangEn],
    [el.btnSettingsLangEs, el.btnSettingsLangEn],
  ]) {
    if (esBtn) esBtn.classList.toggle("active", clean === "es");
    if (enBtn) enBtn.classList.toggle("active", clean === "en");
  }

  renderQuickActionsMenus();
  renderWelcomeGrid();
  syncMcpStatusInModal();
  if (state.config) {
    updateCliPermissionsUI(state.config.cli_permissions || "auto");
    const pinMode = state.config.pin_mode || (state.config.always_on_top ? "always" : "off");
    updatePinUI(pinMode);
  }
  if (CLI_TAB_META[state.activeTab]) {
    updateCliSubbar(state.activeTab);
    renderCliModelPopover(state.activeTab);
  }
}

async function handleChangeLanguage(lang) {
  const clean = lang === "en" ? "en" : "es";
  if (clean === state.language) return;
  applyLanguageToUI(clean);
  try {
    const res = await apiPost("/api/settings/language", { language: clean });
    if (res.config) state.config = res.config;
    showToast(res.message || (clean === "en" ? "Language: English" : "Idioma: Español"), "ok");
  } catch (err) {
    showToast(err.message, "err");
  }
}

/* ================= INICIALIZACIÓN ================= */
async function initApp() {
  cacheElements();
  bindEvents();

  try {
    const boot = await apiGet("/api/bootstrap");
    state.config = boot.config;
    state.language = boot.language === "en" ? "en" : "es";
    state.githubRepoUrl = String(boot.github_repo_url || "").trim();
    state.catalog = boot.catalog;
    state.conversations = boot.conversations || [];
    state.draftModelsByProvider = boot.models_by_provider || {};
    state.wsPort = boot.ws_port || 0;
    state.agentStatus = boot.agent_status || { clis: [], mcp_registered: false };
    state.ptyAlive = boot.active_pty_sessions || {};
    el.appdataPathLabel.textContent = boot.appdata_dir || "%APPDATA%\\AutoCAD_AI_Assistant\\";
    if (el.appVersionLabel && boot.app_version) {
      el.appVersionLabel.textContent = `v${boot.app_version}`;
    }
    if (el.welcomeVersionText && boot.app_version) {
      el.welcomeVersionText.textContent = `v${boot.app_version}`;
    }
    if (el.btnWelcomeGithub) {
      el.btnWelcomeGithub.classList.toggle("hidden", !state.githubRepoUrl);
    }
    applyUpdateBadge(boot.update_info);

    applyConfigToUI();
    applyLanguageToUI(state.language);
    state.currentConversationId = boot.initial_conversation_id || null;
    state.messages = boot.initial_messages || [];
    renderConversationList();
    renderMessages();
    renderTabsMetadata();
    renderWelcomeGrid();

    // Mostrar pantalla inicial de elección de IA al abrir
    switchTab("welcome", false);

    setTimeout(() => refreshCadStatus(true), 250);
    setTimeout(async () => {
      try {
        const u = await apiGet("/api/system/update", 5000);
        applyUpdateBadge(u);
      } catch {}
    }, 3500);
  } catch (err) {
    showToast("Error al iniciar la aplicación: " + err.message, "err");
  }
}

function applyConfigToUI() {
  const cfg = state.config;
  if (!cfg) return;

  const pid = cfg.active_provider || "gemini";
  const pCfg = (cfg.providers && cfg.providers[pid]) || {};

  el.providerDot.textContent = PROVIDER_SHORT_LABELS[pid] || pid;
  const previewOn = Boolean(cfg.preview_mode);
  el.chkPreviewMode.checked = previewOn;
  el.previewPill.classList.toggle("active", previewOn);

  const verifyOn = cfg.agent_verify_mode !== false;
  el.chkAgentVerify.checked = verifyOn;
  el.verifyPill.classList.toggle("active", verifyOn);

  const pinMode = cfg.pin_mode || (cfg.always_on_top ? "always" : "off");
  updatePinUI(pinMode);
  updateCliPermissionsUI(cfg.cli_permissions || "auto");

  const models =
    pCfg.models_cache && pCfg.models_cache.length > 0
      ? pCfg.models_cache
      : state.draftModelsByProvider[pid] || [pCfg.model || ""];

  populateSelect(el.liveModelSelect, models, pCfg.model);
  renderApiModelBottomPopover(pid, models, pCfg.model);
}

function renderApiModelBottomPopover(pid, models, selectedValue) {
  const providerName = (PROVIDER_SHORT_LABELS[pid] || pid || "API").toUpperCase();
  el.apiModelPopoverHeader.textContent = `MODELO · ${providerName}`;
  el.apiModelLabel.textContent = selectedValue || "Modelo";
  el.apiModelOptions.innerHTML = "";

  const unique = [...new Set((models || []).filter(Boolean))];
  if (selectedValue && !unique.includes(selectedValue)) unique.unshift(selectedValue);
  if (unique.length === 0) {
    const empty = document.createElement("div");
    empty.className = "perm-option-desc";
    empty.style.padding = "6px 8px";
    empty.textContent = "Configura tu proveedor en ⚙️ para cargar modelos.";
    el.apiModelOptions.appendChild(empty);
    return;
  }

  for (const m of unique) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "perm-option";
    const isSel = m === selectedValue;
    btn.innerHTML = `
      <div class="perm-option-title" style="width:100%;">
        <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${escapeHtml(m)}</span>
        <span class="perm-check ${isSel ? "" : "hidden"}" style="margin-left:auto;">✓</span>
      </div>
    `;
    btn.addEventListener("click", async () => {
      el.apiModelPopover.classList.add("hidden");
      if (m === el.liveModelSelect.value) return;
      const prev = el.liveModelSelect.value;
      el.liveModelSelect.value = m;
      try {
        const res = await apiPost("/api/settings/model", { model: m });
        if (res.config) state.config = res.config;
        applyConfigToUI();
        showToast(`Modelo activo: ${m}`, "ok");
      } catch (err) {
        el.liveModelSelect.value = prev;
        showToast("No se pudo cambiar el modelo: " + err.message, "err");
      }
    });
    el.apiModelOptions.appendChild(btn);
  }
}

function renderCliModelPopover(cliId) {
  const src = getLang() === "en" ? CLI_MODEL_ACTIONS_EN : CLI_MODEL_ACTIONS;
  const cfg = src[cliId] || src.agy;
  el.cliModelPopoverHeader.textContent = cfg.header;
  el.cliModelOptions.innerHTML = "";

  for (const opt of cfg.options) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "perm-option";
    btn.innerHTML = `
      <div class="perm-option-title" style="width:100%;">
        <span>${escapeHtml(opt.title)}</span>
        <span class="model-cmd-badge">${escapeHtml(opt.cmd)}</span>
      </div>
      <div class="perm-option-desc">${escapeHtml(opt.desc)}</div>
    `;
    btn.addEventListener("click", () => handleCliModelCommand(opt.cmd));
    el.cliModelOptions.appendChild(btn);
  }
}

async function handleCliModelCommand(command) {
  el.cliModelPopover.classList.add("hidden");
  const cliId = state.activeTab;
  if (!CLI_TAB_META[cliId]) return;

  if (!state.ptyAlive[cliId]) {
    showToast("Inicia primero la sesión de esta IA para elegir su modelo.", "err");
    return;
  }

  try {
    const res = await apiPost("/api/pty/command", { cli_id: cliId, command });
    showToast(res.message || `Comando ${command} enviado`, res.ok ? "ok" : "err");
    const entry = state.terminals[cliId];
    if (entry && entry.term) entry.term.focus();
  } catch (err) {
    showToast("No se pudo abrir el selector de modelos: " + err.message, "err");
  }
}

let latestUpdateUrl = "";
function applyUpdateBadge(info) {
  if (!el.btnUpdateBadge) return;
  if (info && info.available && info.url) {
    latestUpdateUrl = String(info.url);
    el.btnUpdateBadge.textContent = `Actualizar v${info.latest}`;
    el.btnUpdateBadge.classList.remove("hidden");
  } else {
    el.btnUpdateBadge.classList.add("hidden");
  }
}

function renderQuickActionsMenus() {
  const actionsList = getLang() === "en" ? CAD_QUICK_ACTIONS_EN : CAD_QUICK_ACTIONS;
  const fill = (container, mode) => {
    if (!container) return;
    container.innerHTML = "";
    for (const act of actionsList) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "perm-option";
      btn.innerHTML = `
        <div class="perm-option-title"><span>${escapeHtml(act.title)}</span></div>
        <div class="perm-option-desc">${escapeHtml(act.desc)}</div>
      `;
      btn.addEventListener("click", async () => {
        if (mode === "cli") {
          el.cliActionsPopover.classList.add("hidden");
          const cliId = state.activeTab;
          if (!CLI_TAB_META[cliId] || !state.ptyAlive[cliId]) {
            showToast("Espera a que cargue la sesión de esta IA para enviar la acción.", "err");
            return;
          }
          try {
            const res = await apiPost("/api/pty/command", { cli_id: cliId, command: act.prompt });
            showToast(res.ok ? `Acción enviada: ${act.title}` : res.message, res.ok ? "ok" : "err");
            const entry = state.terminals[cliId];
            if (entry && entry.term) entry.term.focus();
          } catch (err) {
            showToast("No se pudo enviar la acción: " + err.message, "err");
          }
        } else {
          el.apiActionsPopover.classList.add("hidden");
          el.promptInput.value = act.prompt;
          autoResizeTextarea();
          el.promptInput.focus();
          showToast(`Acción lista: ${act.title}. Pulsa Enter para enviar.`, "ok");
        }
      });
      container.appendChild(btn);
    }
  };
  fill(el.cliActionsOptions, "cli");
  fill(el.apiActionsOptions, "api");
}

function populateSelect(selectEl, items, selectedValue) {
  selectEl.innerHTML = "";
  const unique = [...new Set(items.filter((x) => x && x !== "Sin modelos"))];
  if (selectedValue && selectedValue !== "Sin modelos" && !unique.includes(selectedValue)) {
    unique.unshift(selectedValue);
  }
  if (unique.length === 0) {
    const opt = document.createElement("option");
    opt.value = "";
    opt.textContent = "Sin modelos";
    opt.selected = true;
    selectEl.appendChild(opt);
    return;
  }
  for (const m of unique) {
    const opt = document.createElement("option");
    opt.value = m;
    opt.textContent = m;
    if (m === selectedValue) opt.selected = true;
    selectEl.appendChild(opt);
  }
}

function updateCliPermissionsUI(mode) {
  const isAuto = mode !== "ask";
  el.cliPermLabel.textContent = isAuto ? t("perm_val_auto") : t("perm_val_ask");
  el.cliPermLabel.className = "perm-value " + (isAuto ? "auto" : "ask");
  el.checkPermAuto.classList.toggle("hidden", !isAuto);
  el.checkPermAsk.classList.toggle("hidden", isAuto);
}

async function handleSelectCliPermission(mode) {
  el.permPopover.classList.add("hidden");
  const curMode = (state.config && state.config.cli_permissions) || "auto";
  if (mode === curMode) return;

  const cliId = CLI_TAB_META[state.activeTab] ? state.activeTab : "";
  const entry = cliId ? state.terminals[cliId] : null;
  const rows = (entry && entry.term && entry.term.rows) || 28;
  const cols = (entry && entry.term && entry.term.cols) || 86;

  try {
    const res = await apiPost("/api/pty/permissions", {
      mode,
      cli_id: cliId,
      rows,
      cols,
    });
    if (res.config) state.config = res.config;
    updateCliPermissionsUI(res.cli_permissions || mode);
    if (res.restarted) {
      // Limpiar pantallas de sesiones reiniciadas para recibir la salida fresca sin basura previa
      Object.entries(state.terminals).forEach(([cid, tEntry]) => {
        if (state.ptyAlive[cid] && tEntry && tEntry.term) {
          tEntry.term.reset();
        }
      });
    }
    showToast(res.message || "Permisos actualizados", "ok");
    if (entry && state.activeTab === cliId) entry.term.focus();
  } catch (err) {
    showToast("No se pudieron cambiar los permisos: " + err.message, "err");
  }
}

function updatePinUI(pinMode) {
  el.btnPin.classList.remove("active", "pin-auto");
  if (pinMode === "auto") {
    el.btnPin.classList.add("pin-auto");
    el.btnPin.title = "Solo sobre AutoCAD (clic para fijar sobre todo)";
  } else if (pinMode === "always") {
    el.btnPin.classList.add("active");
    el.btnPin.title = "Siempre visible sobre todo (clic para modo normal)";
  } else {
    el.btnPin.title = "Ventana normal (clic para activar Solo sobre AutoCAD)";
  }
}

/* ================= PESTAÑAS MULTI-IA Y PANTALLA DE BIENVENIDA ================= */
function getCliInfo(cliId) {
  const list = (state.agentStatus && state.agentStatus.clis) || [];
  return list.find((c) => c.id === cliId) || null;
}

function renderTabsMetadata() {
  document.querySelectorAll(".ai-tab").forEach((btn) => {
    const tid = btn.dataset.tab;
    const isActive = tid === state.activeTab;
    btn.classList.toggle("active", isActive);
    btn.setAttribute("aria-selected", isActive ? "true" : "false");

    const dot = btn.querySelector(".tab-dot");
    const plus = btn.querySelector(".tab-plus");
    if (CLI_TAB_META[tid]) {
      const info = getCliInfo(tid);
      const installed = Boolean(info && info.installed);
      const alive = Boolean(state.ptyAlive[tid]);
      if (dot) dot.classList.toggle("hidden", !alive);
      if (plus) plus.classList.toggle("hidden", installed);
    }
  });
}

function renderWelcomeGrid() {
  el.welcomeAiGrid.innerHTML = "";

  // 1) Los 4 agentes CLI integrados (sin API Key)
  for (const cliId of ["agy", "codex", "claude", "opencode"]) {
    const meta = getLocalizedCliMeta(cliId);
    const info = getCliInfo(cliId);
    const installed = Boolean(info && info.installed);
    const alive = Boolean(state.ptyAlive[cliId]);

    const card = document.createElement("button");
    card.type = "button";
    card.className = "welcome-ai-card" + (meta.featured ? " featured" : "");

    const left = document.createElement("div");
    left.className = "welcome-card-info";

    const top = document.createElement("div");
    top.className = "welcome-card-top";

    const title = document.createElement("span");
    title.className = "welcome-card-title";
    title.textContent = meta.title;

    const badge = document.createElement("span");
    if (alive) {
      badge.className = "welcome-badge ready";
      badge.textContent = t("badge_active");
    } else if (installed) {
      badge.className = "welcome-badge ready";
      badge.textContent = t("badge_ready");
    } else {
      badge.className = "welcome-badge install";
      badge.textContent = t("badge_install");
    }

    top.appendChild(title);
    top.appendChild(badge);

    const desc = document.createElement("span");
    desc.className = "welcome-card-desc";
    desc.textContent = meta.desc;

    left.appendChild(top);
    left.appendChild(desc);

    const arrow = document.createElement("span");
    arrow.className = "welcome-card-arrow";
    arrow.textContent = "›";

    card.appendChild(left);
    card.appendChild(arrow);
    card.addEventListener("click", () => switchTab(cliId, true));
    el.welcomeAiGrid.appendChild(card);
  }

  // 2) Pestaña Chat API (API Keys / Ollama / LM Studio)
  const apiCard = document.createElement("button");
  apiCard.type = "button";
  apiCard.className = "welcome-ai-card";
  apiCard.innerHTML = `
    <div class="welcome-card-info">
      <div class="welcome-card-top">
        <span class="welcome-card-title">${escapeHtml(t("welcome_api_title"))}</span>
        <span class="welcome-badge api">API / Local</span>
      </div>
      <span class="welcome-card-desc">${escapeHtml(t("welcome_api_desc"))}</span>
    </div>
    <span class="welcome-card-arrow">›</span>
  `;
  apiCard.addEventListener("click", () => switchTab("chat_api", true));
  el.welcomeAiGrid.appendChild(apiCard);
}

async function switchTab(tabId, persist = true) {
  state.activeTab = tabId;
  renderTabsMetadata();

  el.viewWelcome.classList.toggle("hidden", tabId !== "welcome");
  el.viewCli.classList.toggle("hidden", !CLI_TAB_META[tabId]);
  el.viewChatApi.classList.toggle("hidden", tabId !== "chat_api");

  if (persist) {
    apiPost("/api/ui/tab", { tab: tabId }).catch(() => {});
  }

  if (tabId === "welcome") {
    renderWelcomeGrid();
    return;
  }

  if (tabId === "chat_api") {
    scrollChatToBottom();
    if (state.config && !state.config.configured) {
      openSettingsModal();
    } else {
      el.promptInput.focus();
    }
    return;
  }

  if (CLI_TAB_META[tabId]) {
    await activateCliTab(tabId);
  }
}

/* ================= TERMINAL EMBEBIDA XTERM.JS + CONPTY ================= */
function ensureTerminalInstance(cliId) {
  if (state.terminals[cliId]) return state.terminals[cliId];

  const pane = document.createElement("div");
  pane.className = "cli-term-pane";
  pane.dataset.cli = cliId;
  el.cliTerminalsHost.appendChild(pane);

  const TerminalCtor = window.Terminal;
  const FitAddonCtor = window.FitAddon && window.FitAddon.FitAddon;
  const term = new TerminalCtor({
    cursorBlink: true,
    fontFamily: '"Cascadia Code", "JetBrains Mono", Consolas, monospace',
    fontSize: 13,
    lineHeight: 1.24,
    scrollback: 3000,
    convertEol: false,
    theme: {
      background: "#0a0a0c",
      foreground: "#f4f1f2",
      cursor: "#e53935",
      cursorAccent: "#0a0a0c",
      selectionBackground: "rgba(229, 57, 53, 0.30)",
      black: "#151215",
      red: "#ff5252",
      green: "#4cc38a",
      yellow: "#f59e0b",
      blue: "#ff7a7a",
      magenta: "#e879f9",
      cyan: "#fda4af",
      white: "#f1e9eb",
      brightBlack: "#7a6f73",
      brightRed: "#ff8a8a",
      brightGreen: "#6ee7b7",
      brightYellow: "#fcd34d",
      brightBlue: "#fecaca",
      brightMagenta: "#f0abfc",
      brightCyan: "#ffe4e6",
      brightWhite: "#ffffff",
    },
  });

  const fitAddon = FitAddonCtor ? new FitAddonCtor() : null;
  if (fitAddon) term.loadAddon(fitAddon);
  term.open(pane);

  const entry = { term, fitAddon, ws: null, paneEl: pane };
  state.terminals[cliId] = entry;

  // Atajos cómodos: Ctrl+C copia si hay selección; Ctrl+V pega texto o imagen
  term.attachCustomKeyEventHandler((ev) => {
    if (ev.type !== "keydown") return true;
    if (ev.ctrlKey && !ev.shiftKey && ev.key.toLowerCase() === "c") {
      if (term.hasSelection()) {
        navigator.clipboard.writeText(term.getSelection()).catch(() => {});
        term.clearSelection();
        return false;
      }
      return true;
    }
    if (ev.ctrlKey && !ev.shiftKey && ev.key.toLowerCase() === "v") {
      // Dejar que el evento global 'paste' maneje tanto texto como imágenes
      return false;
    }
    return true;
  });

  term.onData((data) => {
    if (entry.ws && entry.ws.readyState === WebSocket.OPEN) {
      entry.ws.send(JSON.stringify({ type: "input", data }));
    }
  });

  connectTerminalWebSocket(cliId, entry);
  return entry;
}

const startingCliTabs = {};

function connectTerminalWebSocket(cliId, entry, attempt = 0) {
  if (!state.wsPort) return;
  if (entry.ws && (entry.ws.readyState === WebSocket.OPEN || entry.ws.readyState === WebSocket.CONNECTING)) {
    return;
  }
  if (entry.reconnectTimer) {
    clearTimeout(entry.reconnectTimer);
    entry.reconnectTimer = null;
  }

  const ws = new WebSocket(`ws://127.0.0.1:${state.wsPort}/${cliId}`);
  entry.ws = ws;

  ws.onopen = () => {
    if (entry.ws !== ws) return;
    entry.reconnectAttempt = 0;
    fitTerminal(cliId);
  };

  ws.onmessage = (event) => {
    if (entry.ws !== ws) return;
    try {
      const msg = JSON.parse(event.data);
      if (msg.type === "snapshot" && msg.data) {
        entry.term.reset();
        entry.term.write(msg.data);
      } else if (msg.type === "output" && msg.data) {
        state.lastPtyActivityMs = Date.now();
        entry.term.write(msg.data);
      } else if (msg.type === "status") {
        state.ptyAlive[cliId] = Boolean(msg.alive);
        renderTabsMetadata();
        if (state.activeTab === cliId) {
          updateCliSubbar(cliId);
        }
      }
    } catch {}
  };

  ws.onclose = () => {
    if (entry.ws !== ws) return;
    entry.ws = null;
    if (state.ptyAlive[cliId] && attempt < 6) {
      const delay = Math.min(4000, 350 * Math.pow(2, attempt));
      entry.reconnectTimer = setTimeout(() => {
        if (state.ptyAlive[cliId] && !entry.ws) {
          connectTerminalWebSocket(cliId, entry, attempt + 1);
        }
      }, delay);
    }
  };
}

function fitTerminal(cliId) {
  if (!CLI_TAB_META[cliId]) return;
  const entry = state.terminals[cliId];
  if (!entry || !entry.fitAddon) return;
  if (state.activeTab !== cliId) return;
  try {
    entry.fitAddon.fit();
    const dims = { rows: entry.term.rows || 28, cols: entry.term.cols || 80 };
    if (entry.ws && entry.ws.readyState === WebSocket.OPEN) {
      entry.ws.send(JSON.stringify({ type: "resize", rows: dims.rows, cols: dims.cols }));
    }
  } catch {}
}

function fitActiveTerminal() {
  fitTerminal(state.activeTab);
}

function updateCliSubbar(cliId) {
  const meta = getLocalizedCliMeta(cliId);
  const alive = Boolean(state.ptyAlive[cliId]);
  el.cliSessionTitle.textContent = meta ? meta.title : cliId;
  el.cliSessionDot.className = "status-dot " + (alive ? "online" : "offline");
  const mcpOk = Boolean(state.agentStatus && state.agentStatus.mcp_registered);
  el.cliMcpPill.textContent = mcpOk ? "MCP autocad-ia ✓" : "MCP autocad-ia";
}

async function activateCliTab(cliId, forceRestart = false) {
  const meta = CLI_TAB_META[cliId];
  if (!meta) return false;
  const info = getCliInfo(cliId);
  const installed = Boolean(info && info.installed);
  const alive = Boolean(state.ptyAlive[cliId]);

  updateCliSubbar(cliId);

  // Ocultar todas las terminales excepto la activa
  Object.values(state.terminals).forEach((t) => t.paneEl.classList.remove("active"));

  // Si no está instalado y no hay un instalador vivo corriendo en la pestaña
  if (!installed && !alive) {
    el.cliTerminalsHost.classList.add("hidden");
    el.cliNotInstalled.classList.remove("hidden");
    el.installCliName.textContent = meta.title;
    el.installCliDesc.textContent = meta.desc;
    el.installCliCmd.textContent = (info && info.install_hint) || "";
    const downloadUrl = info && info.download_url ? String(info.download_url) : "";
    if (downloadUrl) {
      el.btnCliInstallHere.classList.remove("hidden");
      el.btnCliInstallHere.textContent = (info && info.download_label) || "Descargar Google Antigravity";
      el.btnCliCopyInstall.textContent = "Copiar enlace";
      if (el.installCliHelp) {
        el.installCliHelp.textContent =
          "1) Pulsa «Descargar Google Antigravity» e instálalo. 2) Inicia sesión con tu cuenta de Google. 3) Regresa aquí y pulsa «Ya lo instalé · Verificar».";
      }
    } else {
      el.btnCliInstallHere.classList.remove("hidden");
      el.btnCliInstallHere.textContent = "Instalar aquí";
      el.btnCliCopyInstall.textContent = "Copiar comando";
      if (el.installCliHelp) {
        el.installCliHelp.textContent =
          "Al terminar la instalación, pulsa «Ya lo instalé · Verificar» o «↻ Reiniciar» arriba y se abrirá conectado automáticamente a AutoCAD.";
      }
    }
    return false;
  }

  el.cliNotInstalled.classList.add("hidden");
  el.cliTerminalsHost.classList.remove("hidden");

  const entry = ensureTerminalInstance(cliId);
  entry.paneEl.classList.add("active");
  connectTerminalWebSocket(cliId, entry);

  // Ajustar dimensiones antes de lanzar ConPTY
  await new Promise((r) => setTimeout(r, 40));
  if (state.activeTab === cliId) {
    fitTerminal(cliId);
  }
  const rows = entry.term.rows || 28;
  const cols = entry.term.cols || 80;

  let startedOk = alive;
  if (!alive || forceRestart) {
    if (startingCliTabs[cliId] && !forceRestart) {
      return true;
    }
    startingCliTabs[cliId] = true;
    try {
      if (forceRestart) {
        entry.term.reset();
      }
      const res = await apiPost("/api/pty/start", {
        cli_id: cliId,
        rows,
        cols,
        restart: forceRestart,
      });
      if (res.ok) {
        startedOk = true;
        state.ptyAlive[cliId] = true;
        renderTabsMetadata();
        if (state.activeTab === cliId) {
          updateCliSubbar(cliId);
        }
      } else {
        startedOk = false;
        showToast(res.message || "No se pudo iniciar la IA", "err");
      }
    } catch (err) {
      startedOk = false;
      showToast("No se pudo iniciar la IA: " + err.message, "err");
    } finally {
      startingCliTabs[cliId] = false;
    }
  }

  if (state.activeTab === cliId) {
    entry.term.focus();
    setTimeout(() => fitTerminal(cliId), 180);
  }
  return startedOk;
}

async function handleInstallCurrentCli() {
  const cliId = state.activeTab;
  if (!CLI_TAB_META[cliId]) return;

  const info = getCliInfo(cliId);
  if (info && info.download_url) {
    try {
      const res = await apiPost("/api/system/open-url", { url: info.download_url });
      showToast(res.message || "Abriendo página de descarga...", res.ok ? "ok" : "err");
    } catch (err) {
      showToast("No se pudo abrir el enlace: " + err.message, "err");
    }
    return;
  }

  el.cliNotInstalled.classList.add("hidden");
  el.cliTerminalsHost.classList.remove("hidden");

  const entry = ensureTerminalInstance(cliId);
  entry.paneEl.classList.add("active");
  entry.term.reset();
  connectTerminalWebSocket(cliId, entry);
  await new Promise((r) => setTimeout(r, 40));
  if (state.activeTab === cliId) fitTerminal(cliId);

  try {
    const res = await apiPost("/api/pty/install", {
      cli_id: cliId,
      rows: entry.term.rows || 28,
      cols: entry.term.cols || 80,
    });
    showToast(res.message || "Instalador iniciado", res.ok ? "ok" : "err");
    if (!res.ok && state.activeTab === cliId) {
      el.cliTerminalsHost.classList.add("hidden");
      el.cliNotInstalled.classList.remove("hidden");
      return;
    }
    if (state.activeTab === cliId) entry.term.focus();
  } catch (err) {
    showToast("No se pudo lanzar el instalador: " + err.message, "err");
    if (state.activeTab === cliId) {
      el.cliTerminalsHost.classList.add("hidden");
      el.cliNotInstalled.classList.remove("hidden");
    }
  }
}

async function refreshAgentStatusData() {
  try {
    state.agentStatus = await apiGet("/api/agent/status");
    renderTabsMetadata();
    renderWelcomeGrid();
    syncMcpStatusInModal();
    if (CLI_TAB_META[state.activeTab]) {
      updateCliSubbar(state.activeTab);
    }
  } catch {}
}

/* ================= ESTADO AUTOCAD ================= */
let cadCheckInFlight = false;
async function refreshCadStatus(silent = true) {
  if (cadCheckInFlight) return;
  cadCheckInFlight = true;
  try {
    const status = await apiGet("/api/cad/status");
    state.cadStatus = status;
    if (status.connected && status.busy) {
      el.cadDot.className = "status-dot busy";
      el.cadStatusText.textContent = `${status.doc_name || "AutoCAD"} · Comando activo`;
      if (!silent) showToast(status.message || "AutoCAD tiene un comando activo", "err");
    } else if (status.connected) {
      el.cadDot.className = "status-dot online";
      const parts = [status.doc_name];
      if (status.units_label) parts.push(status.units_label);
      if (status.active_layer) parts.push(`Capa: ${status.active_layer}`);
      const selCount = status.selection ? status.selection.count : 0;
      if (selCount > 0) parts.push(`${selCount} sel.`);
      el.cadStatusText.textContent = parts.join(" · ");
      if (!silent) showToast(`Conectado a ${status.doc_name}`, "ok");
    } else {
      el.cadDot.className = "status-dot offline";
      el.cadStatusText.textContent = "AutoCAD no detectado (abre un dibujo)";
      if (!silent) showToast(status.message || "AutoCAD no detectado", "err");
    }
  } catch (err) {
    el.cadDot.className = "status-dot offline";
    el.cadStatusText.textContent = "Sin conexión con AutoCAD";
    if (!silent) showToast("Error consultando AutoCAD: " + err.message, "err");
  } finally {
    cadCheckInFlight = false;
  }
}

/* ================= CONVERSACIONES (SQLITE - CHAT API) ================= */
function openDrawer() {
  el.drawerBackdrop.classList.remove("hidden");
  el.historyDrawer.classList.add("open");
}

function closeDrawer() {
  el.drawerBackdrop.classList.add("hidden");
  el.historyDrawer.classList.remove("open");
}

async function refreshConversations() {
  state.conversations = await apiGet("/api/conversations");
  renderConversationList();
}

function renderConversationList() {
  el.conversationList.innerHTML = "";
  if (!state.conversations.length) {
    const empty = document.createElement("p");
    empty.className = "help-text";
    empty.style.padding = "12px";
    empty.textContent = "Aún no tienes conversaciones guardadas.";
    el.conversationList.appendChild(empty);
    return;
  }

  for (const conv of state.conversations) {
    const row = document.createElement("div");
    row.className = "conv-item" + (conv.id === state.currentConversationId ? " active" : "");

    const main = document.createElement("div");
    main.className = "conv-main";

    const title = document.createElement("div");
    title.className = "conv-title";
    title.textContent = conv.title || "Conversación sin título";

    const meta = document.createElement("div");
    meta.className = "conv-meta";
    const countLabel = `${conv.message_count || 0} msg`;
    meta.textContent = conv.model ? `${conv.model} · ${countLabel}` : countLabel;

    main.appendChild(title);
    main.appendChild(meta);
    main.addEventListener("click", async () => {
      await loadConversation(conv.id);
      closeDrawer();
    });

    const actions = document.createElement("div");
    actions.className = "conv-actions";

    const btnRename = document.createElement("button");
    btnRename.className = "conv-action-btn";
    btnRename.title = "Renombrar";
    btnRename.innerHTML = `<svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z"/></svg>`;
    btnRename.addEventListener("click", (e) => {
      e.stopPropagation();
      startInlineRename(conv, title);
    });

    const btnDelete = document.createElement("button");
    btnDelete.className = "conv-action-btn danger";
    btnDelete.title = "Eliminar";
    btnDelete.innerHTML = `<svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2"><polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14H6L5 6"/><path d="M10 11v6"/><path d="M14 11v6"/></svg>`;
    btnDelete.addEventListener("click", async (e) => {
      e.stopPropagation();
      await deleteConversation(conv.id);
    });

    actions.appendChild(btnRename);
    actions.appendChild(btnDelete);
    row.appendChild(main);
    row.appendChild(actions);
    el.conversationList.appendChild(row);
  }
}

function startInlineRename(conv, titleEl) {
  const input = document.createElement("input");
  input.type = "text";
  input.className = "conv-rename-input";
  input.value = conv.title || "";
  input.addEventListener("click", (e) => e.stopPropagation());
  titleEl.replaceWith(input);
  input.focus();
  input.select();

  let done = false;
  const finish = async (save) => {
    if (done) return;
    done = true;
    const newVal = input.value.trim();
    if (save && newVal && newVal !== conv.title) {
      try {
        await apiPost("/api/conversations/rename", { id: conv.id, title: newVal });
        await refreshConversations();
      } catch (err) {
        showToast("No se pudo renombrar: " + err.message, "err");
        renderConversationList();
      }
    } else {
      renderConversationList();
    }
  };

  input.addEventListener("keydown", (ev) => {
    ev.stopPropagation();
    if (ev.key === "Enter") finish(true);
    if (ev.key === "Escape") finish(false);
  });
  input.addEventListener("blur", () => finish(true));
}

async function deleteConversation(convId) {
  if (state.isSending && state.currentConversationId === convId) {
    showToast("Espera a que termine la respuesta actual antes de eliminar esta conversación.", "err");
    return;
  }
  try {
    await apiPost("/api/conversations/delete", { id: convId });
    if (state.currentConversationId === convId) {
      state.currentConversationId = null;
      state.messages = [];
    }
    await refreshConversations();
    if (!state.currentConversationId && state.conversations.length > 0) {
      await loadConversation(state.conversations[0].id);
    } else {
      renderMessages();
    }
    showToast("Conversación eliminada");
  } catch (err) {
    showToast("No se pudo eliminar: " + err.message, "err");
  }
}

async function loadConversation(convId) {
  if (state.isSending) {
    showToast("Espera a que termine la respuesta actual antes de cambiar de conversación.", "err");
    return;
  }
  state.currentConversationId = convId;
  state.messages = await apiGet(`/api/conversations/${convId}/messages`);
  renderConversationList();
  renderMessages();
}

function startNewChat() {
  if (state.isSending) {
    showToast("Espera a que termine la respuesta actual antes de crear un nuevo chat.", "err");
    return;
  }
  state.currentConversationId = null;
  state.messages = [];
  state.pendingAttachments = [];
  renderPendingAttachments();
  renderConversationList();
  renderMessages();
  closeDrawer();
  el.promptInput.focus();
}

/* ================= MENSAJES ESTILO GEMINI (CHAT API) ================= */
function renderMessages() {
  el.messagesList.innerHTML = "";
  const hasMessages = state.messages.length > 0;
  el.emptyState.classList.toggle("hidden", hasMessages);
  for (const msg of state.messages) {
    el.messagesList.appendChild(createMessageNode(msg));
  }
  scrollChatToBottom();
}

function createStepRowsNode(steps) {
  const list = document.createElement("div");
  list.className = "step-list";
  for (const s of steps) {
    const row = document.createElement("div");
    row.className = `step-row ${s.status || "active"}`;
    const icon = document.createElement("span");
    icon.className = "step-icon";
    if (s.status === "active") icon.innerHTML = `<span class="step-spinner"></span>`;
    else if (s.status === "done") icon.textContent = "✓";
    else if (s.status === "warn") icon.textContent = "!";
    else if (s.status === "error") icon.textContent = "✕";

    const textWrap = document.createElement("div");
    textWrap.className = "step-text";
    const label = document.createElement("span");
    label.className = "step-label";
    label.textContent = s.label || "";
    textWrap.appendChild(label);
    if (s.detail) {
      const detail = document.createElement("span");
      detail.className = "step-detail";
      detail.textContent = s.detail;
      detail.title = s.detail;
      textWrap.appendChild(detail);
    }
    row.appendChild(icon);
    row.appendChild(textWrap);
    list.appendChild(row);
  }
  return list;
}

function createMessageNode(msg) {
  if (msg.role === "user") {
    const wrapper = document.createElement("div");
    wrapper.className = "msg user";
    if (msg.attachments && msg.attachments.length > 0) {
      const attRow = document.createElement("div");
      attRow.className = "msg-attachments";
      for (const att of msg.attachments) {
        if (att.kind === "image" && att.thumbnail_data_url) {
          const img = document.createElement("img");
          img.className = "msg-thumb";
          img.src = att.thumbnail_data_url;
          img.alt = att.name;
          img.title = att.name;
          attRow.appendChild(img);
        } else {
          const pill = document.createElement("span");
          pill.className = "msg-file-pill" + (att.kind === "cad" ? " cad" : "");
          pill.textContent = (att.kind === "cad" ? "CAD · " : "") + att.name;
          pill.title = att.path || att.name;
          attRow.appendChild(pill);
        }
      }
      wrapper.appendChild(attRow);
    }
    const bubble = document.createElement("div");
    bubble.className = "msg-bubble";
    bubble.textContent = msg.content || "";
    wrapper.appendChild(bubble);
    return wrapper;
  }

  const wrapper = document.createElement("div");
  wrapper.className = "msg assistant";
  const avatar = document.createElement("div");
  avatar.className = "ai-avatar";
  avatar.innerHTML = SPARKLE_SVG;

  const body = document.createElement("div");
  body.className = "ai-turn-body";

  const metaSteps = msg.id ? state.stepsByMsgId[msg.id] : null;
  if (metaSteps && metaSteps.steps && metaSteps.steps.length > 0) {
    const sumWrap = document.createElement("div");
    sumWrap.className = "steps-summary-wrap";
    const btnToggleSteps = document.createElement("button");
    btnToggleSteps.className = "steps-summary-btn";
    btnToggleSteps.textContent = `Proceso completado en ${metaSteps.elapsed_s}s · ${metaSteps.steps.length} pasos ▾`;
    const panel = document.createElement("div");
    panel.className = "steps-summary-panel hidden";
    panel.appendChild(createStepRowsNode(metaSteps.steps));
    btnToggleSteps.addEventListener("click", () => {
      const hidden = panel.classList.toggle("hidden");
      btnToggleSteps.textContent = hidden
        ? `Proceso completado en ${metaSteps.elapsed_s}s · ${metaSteps.steps.length} pasos ▾`
        : `Ocultar pasos (${metaSteps.elapsed_s}s) ▴`;
    });
    sumWrap.appendChild(btnToggleSteps);
    sumWrap.appendChild(panel);
    body.appendChild(sumWrap);
  }

  const mdDiv = document.createElement("div");
  mdDiv.className = "ai-markdown";
  mdDiv.innerHTML = renderMarkdownSafe(msg.content || "");
  body.appendChild(mdDiv);

  if (msg.autolisp && msg.autolisp.trim()) {
    body.appendChild(createCadActionCard(msg));
  }

  wrapper.appendChild(avatar);
  wrapper.appendChild(body);
  return wrapper;
}

function createCadActionCard(msg) {
  const noteLower = (msg.execution_note || "").toLowerCase();
  const hasError =
    !msg.executed &&
    Boolean(noteLower) &&
    (noteLower.includes("error") ||
      noteLower.startsWith("no se pudo") ||
      noteLower.includes("inválido") ||
      noteLower.includes("no respondió"));
  const statusKind = msg.executed ? "executed" : hasError ? "error" : "preview";

  const card = document.createElement("div");
  card.className = `cad-action-card ${statusKind}`;

  const top = document.createElement("div");
  top.className = "cad-action-top";
  const meta = document.createElement("div");
  meta.className = "cad-action-meta";
  const title = document.createElement("span");
  title.className = `cad-action-title ${statusKind}`;
  title.textContent =
    statusKind === "executed"
      ? "✓ Dibujado en AutoCAD"
      : statusKind === "error"
      ? "▲ No se pudo dibujar en AutoCAD"
      : "◎ Listo para revisar (Vista previa)";
  meta.appendChild(title);

  if (msg.execution_note) {
    const note = document.createElement("div");
    note.className = "cad-action-note" + (statusKind === "error" ? " error" : "");
    note.textContent = msg.execution_note;
    meta.appendChild(note);
  }
  top.appendChild(meta);
  card.appendChild(top);

  const btnRow = document.createElement("div");
  btnRow.className = "cad-action-buttons";

  const knownBbox = msg.bbox || (msg.id ? state.bboxByMsgId[msg.id] : null);
  if (knownBbox) {
    const btnFocus = document.createElement("button");
    btnFocus.className = "action-btn focus";
    btnFocus.textContent = "Enfocar en CAD";
    btnFocus.addEventListener("click", async () => {
      try {
        const zRes = await apiPost("/api/cad/zoom", { bbox: knownBbox });
        showToast(zRes.message, zRes.ok ? "ok" : "err");
      } catch (err) {
        showToast("No se pudo enfocar: " + err.message, "err");
      }
    });
    btnRow.appendChild(btnFocus);
  }

  const btnRun = document.createElement("button");
  btnRun.className = msg.executed ? "action-btn" : "action-btn primary";
  btnRun.textContent = msg.executed ? "Volver a ejecutar" : "Ejecutar en AutoCAD";
  btnRun.addEventListener("click", async () => {
    btnRun.disabled = true;
    btnRun.textContent = "Dibujando...";
    try {
      const res = await apiPost("/api/cad/execute", {
        message_id: msg.id || 0,
        autolisp: msg.autolisp,
      });
      msg.executed = Boolean(res.ok);
      msg.execution_note = res.message || "";
      if (res.bbox && msg.id) state.bboxByMsgId[msg.id] = res.bbox;
      renderMessages();
      showToast(res.message || (res.ok ? "Dibujado en AutoCAD" : "Error"), res.ok ? "ok" : "err");
      refreshCadStatus(true);
    } catch (err) {
      btnRun.textContent = msg.executed ? "Volver a ejecutar" : "Ejecutar en AutoCAD";
      showToast("Error al ejecutar: " + err.message, "err");
    } finally {
      btnRun.disabled = false;
    }
  });
  btnRow.appendChild(btnRun);

  const startCollapsed = statusKind === "executed";
  const codeDrawer = document.createElement("div");
  codeDrawer.className = "code-drawer" + (startCollapsed ? " hidden" : "");

  const drawerBar = document.createElement("div");
  drawerBar.className = "code-drawer-bar";
  const lbl = document.createElement("span");
  lbl.textContent = "Código AutoLISP generado";
  const btnCopy = document.createElement("button");
  btnCopy.className = "copy-mini-btn";
  btnCopy.textContent = "Copiar";
  btnCopy.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(msg.autolisp);
      btnCopy.textContent = "Copiado";
      setTimeout(() => (btnCopy.textContent = "Copiar"), 1500);
    } catch {}
  });
  drawerBar.appendChild(lbl);
  drawerBar.appendChild(btnCopy);

  const codePre = document.createElement("pre");
  codePre.className = "lisp-code";
  codePre.textContent = msg.autolisp;
  codeDrawer.appendChild(drawerBar);
  codeDrawer.appendChild(codePre);

  const btnToggleCode = document.createElement("button");
  btnToggleCode.className = "action-btn subtle";
  btnToggleCode.textContent = startCollapsed ? "Ver código ▾" : "Ocultar código ▴";
  btnToggleCode.addEventListener("click", () => {
    const hidden = codeDrawer.classList.toggle("hidden");
    btnToggleCode.textContent = hidden ? "Ver código ▾" : "Ocultar código ▴";
  });
  btnRow.appendChild(btnToggleCode);

  card.appendChild(btnRow);
  card.appendChild(codeDrawer);
  return card;
}

/* ================= PROGRESO EN VIVO (CHAT API) ================= */
let lastRenderedStepsKey = "";

function createLiveThinkingNode() {
  const wrapper = document.createElement("div");
  wrapper.id = "live-thinking-turn";
  wrapper.className = "msg assistant";
  wrapper.innerHTML = `
    <div class="ai-avatar thinking">${SPARKLE_SVG}</div>
    <div class="ai-turn-body">
      <div class="thinking-card">
        <div class="thinking-header">
          <span id="live-phase-text" class="thinking-phase">Procesando tu solicitud...</span>
          <span id="live-timer-text" class="thinking-timer">0.0 s</span>
        </div>
        <div id="live-steps-container"></div>
      </div>
    </div>
  `;
  return wrapper;
}

function updateLiveThinkingNode(job) {
  const phaseEl = document.getElementById("live-phase-text");
  const timerEl = document.getElementById("live-timer-text");
  const stepsContainer = document.getElementById("live-steps-container");
  if (!phaseEl || !timerEl || !stepsContainer) return;

  if (job.phase_text && phaseEl.textContent !== job.phase_text) {
    phaseEl.textContent = job.phase_text;
  }
  timerEl.textContent = `${Number(job.elapsed_s || 0).toFixed(1)} s`;

  const stepsKey = JSON.stringify(job.steps || []);
  if (stepsKey !== lastRenderedStepsKey) {
    lastRenderedStepsKey = stepsKey;
    stepsContainer.innerHTML = "";
    if (Array.isArray(job.steps) && job.steps.length > 0) {
      stepsContainer.appendChild(createStepRowsNode(job.steps));
    }
    scrollChatToBottom();
  }
}

function removeLiveThinkingNode() {
  lastRenderedStepsKey = "";
  const node = document.getElementById("live-thinking-turn");
  if (node) node.remove();
}

function scrollChatToBottom() {
  el.chatContainer.scrollTop = el.chatContainer.scrollHeight;
}

/* ================= ADJUNTOS (CHAT API) ================= */
function renderPendingAttachments() {
  el.pendingAttachments.innerHTML = "";
  if (!state.pendingAttachments.length) {
    el.pendingAttachments.classList.add("hidden");
    return;
  }
  el.pendingAttachments.classList.remove("hidden");
  for (const att of state.pendingAttachments) {
    const chip = document.createElement("div");
    chip.className = "att-chip" + (att.kind === "cad" ? " cad" : "");
    if (att.kind === "image" && att.thumbnail_data_url) {
      const img = document.createElement("img");
      img.className = "att-chip-thumb";
      img.src = att.thumbnail_data_url;
      img.alt = att.name;
      chip.appendChild(img);
    }
    const info = document.createElement("div");
    info.className = "att-chip-info";
    const name = document.createElement("span");
    name.className = "att-chip-name";
    name.textContent = att.name;
    name.title = att.path || att.name;
    const sub = document.createElement("span");
    sub.className = "att-chip-sub";
    sub.textContent = att.summary || att.size_label || att.ext;
    info.appendChild(name);
    info.appendChild(sub);
    chip.appendChild(info);

    const rm = document.createElement("button");
    rm.className = "att-chip-remove";
    rm.textContent = "×";
    rm.addEventListener("click", () => {
      state.pendingAttachments = state.pendingAttachments.filter((a) => a.id !== att.id);
      renderPendingAttachments();
    });
    chip.appendChild(rm);
    el.pendingAttachments.appendChild(chip);
  }
}

async function openAttachDialog() {
  try {
    const res = await apiPost("/api/attachments/pick", {}, 300000);
    if (res.attachments && res.attachments.length > 0) {
      state.pendingAttachments.push(...res.attachments);
      renderPendingAttachments();
    }
    if (res.errors && res.errors.length > 0) showToast(res.errors[0], "err");
  } catch (err) {
    showToast("No se pudo abrir el selector: " + err.message, "err");
  }
}

async function handleCaptureCadView() {
  el.btnCaptureCad.disabled = true;
  try {
    const res = await apiPost("/api/cad/capture");
    if (res.ok && res.attachment) {
      state.pendingAttachments.push(res.attachment);
      renderPendingAttachments();
      showToast(res.message || "Vista de AutoCAD adjuntada", "ok");
    } else {
      showToast(res.error || "No se pudo capturar la vista", "err");
    }
  } catch (err) {
    showToast("Error al capturar vista: " + err.message, "err");
  } finally {
    el.btnCaptureCad.disabled = false;
  }
}

/* ================= ENVÍO DE MENSAJES (CHAT API) ================= */
async function handleSend() {
  if (state.isSending) return;
  const text = el.promptInput.value.trim();
  if (!text && state.pendingAttachments.length === 0) return;

  if (!state.config || !state.config.configured) {
    openSettingsModal();
    showToast("Configura tu API Key o proveedor local en Configuración.", "err");
    return;
  }

  state.isSending = true;
  el.btnSend.disabled = true;

  const attachmentsToSend = [...state.pendingAttachments];
  const promptText = text || "Analiza los archivos adjuntos y dime cómo aplicarlos en AutoCAD.";

  state.messages.push({ id: 0, role: "user", content: promptText, attachments: attachmentsToSend });
  el.promptInput.value = "";
  autoResizeTextarea();
  state.pendingAttachments = [];
  renderPendingAttachments();
  renderMessages();

  el.messagesList.appendChild(createLiveThinkingNode());
  scrollChatToBottom();

  try {
    const startRes = await apiPost("/api/chat/start", {
      conversation_id: state.currentConversationId,
      message: promptText,
      attachment_ids: attachmentsToSend.map((a) => a.id),
      preview_mode: el.chkPreviewMode.checked,
      agent_verify_mode: el.chkAgentVerify.checked,
    });

    const jobId = startRes.job_id;
    let finalRes = null;
    const pollStarted = Date.now();
    const MAX_POLL_MS = 10 * 60 * 1000;

    while (true) {
      if (Date.now() - pollStarted > MAX_POLL_MS) {
        throw new Error("Tiempo de espera agotado al esperar respuesta de la IA.");
      }
      const job = await apiGet(`/api/chat/job/${jobId}`, 15000);
      updateLiveThinkingNode(job);
      if (job.done) {
        finalRes = job.result;
        break;
      }
      await new Promise((r) => setTimeout(r, 450));
    }

    removeLiveThinkingNode();

    if (!finalRes || !finalRes.ok) {
      showToast((finalRes && finalRes.error) || "Ocurrió un error al consultar la IA.", "err");
      if (!finalRes || !finalRes.conversation_id) {
        state.messages.pop();
        state.pendingAttachments = attachmentsToSend;
        renderPendingAttachments();
        renderMessages();
      }
    } else {
      state.currentConversationId = finalRes.conversation_id;
      const msgId = finalRes.assistant_message && finalRes.assistant_message.id;
      if (msgId && finalRes.assistant_message.bbox) state.bboxByMsgId[msgId] = finalRes.assistant_message.bbox;
      if (msgId && Array.isArray(finalRes.steps) && finalRes.steps.length > 0) {
        state.stepsByMsgId[msgId] = { steps: finalRes.steps, elapsed_s: finalRes.elapsed_s || 0 };
      }
      await refreshConversations();
      state.isSending = false;
      await loadConversation(finalRes.conversation_id);
      refreshCadStatus(true);
    }
  } catch (err) {
    removeLiveThinkingNode();
    if (state.messages.length > 0 && state.messages[state.messages.length - 1].id === 0) {
      state.messages.pop();
    }
    state.pendingAttachments = attachmentsToSend;
    renderPendingAttachments();
    renderMessages();
    showToast("Error inesperado: " + err.message, "err");
  } finally {
    state.isSending = false;
    el.btnSend.disabled = false;
    if (state.activeTab === "chat_api") {
      el.promptInput.focus();
    }
  }
}

/* ================= NOTAS DEL DESPACHO ================= */
async function openNotesModal() {
  el.notesModal.classList.remove("hidden");
  el.notesTextarea.disabled = true;
  el.btnSaveNotes.disabled = true;
  el.notesTextarea.value = "";
  el.notesTextarea.placeholder = "Cargando notas del despacho...";
  try {
    const res = await apiGet("/api/notes");
    el.notesTextarea.value = res.content || "";
    el.notesTextarea.placeholder = "Escribe los estándares de tu despacho...";
    if (res.path) el.notesPathLabel.textContent = res.path;
    el.notesTextarea.disabled = false;
    el.btnSaveNotes.disabled = false;
  } catch (err) {
    el.notesTextarea.placeholder = "No se pudieron cargar las notas. Cierra y reintenta.";
    showToast("Error al leer notas: " + err.message, "err");
  }
}

function closeNotesModal() {
  el.notesModal.classList.add("hidden");
}

async function handleSaveNotes() {
  if (el.btnSaveNotes.disabled || el.notesTextarea.disabled) return;
  el.btnSaveNotes.disabled = true;
  try {
    const res = await apiPost("/api/notes", { content: el.notesTextarea.value });
    closeNotesModal();
    showToast(res.message || "Notas guardadas", "ok");
  } catch (err) {
    showToast("No se pudieron guardar las notas: " + err.message, "err");
  } finally {
    el.btnSaveNotes.disabled = false;
  }
}

/* ================= CONFIGURACIÓN (API + MCP) ================= */
function syncMcpStatusInModal() {
  const data = state.agentStatus || {};
  if (data.mcp_registered) {
    el.mcpBadge.textContent = t("mcp_connected");
    el.mcpBadge.className = "mcp-badge ok";
    el.mcpStatusDesc.textContent = `${t("mcp_registered_in")} ${data.mcp_config_path || "~/.gemini/config/mcp_config.json"}`;
  } else {
    el.mcpBadge.textContent = t("mcp_pending");
    el.mcpBadge.className = "mcp-badge";
    el.mcpStatusDesc.textContent = t("mcp_pending_desc");
  }
}

function openSettingsModal() {
  state.draftProvider = (state.config && state.config.active_provider) || "gemini";
  el.testStatus.classList.add("hidden");
  syncMcpStatusInModal();
  renderProviderCards();
  syncSettingsFields();
  el.settingsModal.classList.remove("hidden");
}

function closeSettingsModal() {
  el.settingsModal.classList.add("hidden");
}

function renderProviderCards() {
  el.providerCards.innerHTML = "";
  for (const item of state.catalog) {
    const card = document.createElement("button");
    card.type = "button";
    card.className = "provider-card" + (item.id === state.draftProvider ? " selected" : "");
    const title = document.createElement("span");
    title.className = "provider-card-title";
    title.textContent = item.name;
    const badge = document.createElement("span");
    badge.className = "provider-card-badge";
    badge.textContent = item.badge;
    card.appendChild(title);
    card.appendChild(badge);
    card.addEventListener("click", () => {
      state.draftProvider = item.id;
      el.testStatus.classList.add("hidden");
      renderProviderCards();
      syncSettingsFields();
    });
    el.providerCards.appendChild(card);
  }
}

function syncSettingsFields() {
  const meta = state.catalog.find((p) => p.id === state.draftProvider) || state.catalog[0];
  if (!meta) return;
  const pCfg = (state.config && state.config.providers && state.config.providers[meta.id]) || {};
  el.providerHelp.textContent = meta.help_text || "";
  el.fieldBaseUrl.classList.toggle("hidden", !meta.requires_base_url);
  if (meta.requires_base_url) {
    el.inputBaseUrl.value = pCfg.base_url || meta.default_base_url || "http://localhost:11434";
  }
  el.labelApiKey.textContent = meta.requires_api_key ? "API Key" : "API Key (opcional)";
  el.inputApiKey.placeholder = meta.api_key_placeholder || "";
  el.inputApiKey.value = pCfg.api_key || "";
  el.inputApiKey.type = "password";
  el.btnToggleKey.textContent = "Ver";

  const models =
    pCfg.models_cache && pCfg.models_cache.length > 0
      ? pCfg.models_cache
      : state.draftModelsByProvider[meta.id] || [pCfg.model || ""];
  populateSelect(el.settingsModelSelect, models, pCfg.model);
}

async function handleTestConnection() {
  const testedPid = state.draftProvider;
  el.btnTestConnection.disabled = true;
  el.btnTestConnection.textContent = "Probando conexión...";
  el.testStatus.classList.add("hidden");
  try {
    const res = await apiPost("/api/settings/test", {
      provider_id: testedPid,
      api_key: el.inputApiKey.value.trim(),
      base_url: el.inputBaseUrl.value.trim(),
    });
    if (res.models && res.models.length > 0) {
      state.draftModelsByProvider[testedPid] = res.models;
    }
    if (state.draftProvider !== testedPid) return;
    el.testStatus.textContent = res.message;
    el.testStatus.className = "test-status " + (res.ok ? "ok" : "err");
    if (res.models && res.models.length > 0) {
      const currentSelected = el.settingsModelSelect.value;
      const isDeprecatedGemini =
        testedPid === "gemini" && /^gemini-(1\.|2\.)/i.test(currentSelected);
      const nextSelected =
        !isDeprecatedGemini && res.models.includes(currentSelected) ? currentSelected : res.models[0];
      populateSelect(el.settingsModelSelect, res.models, nextSelected);
    }
  } catch (err) {
    if (state.draftProvider === testedPid) {
      el.testStatus.textContent = "Error al probar conexión: " + err.message;
      el.testStatus.className = "test-status err";
    }
  } finally {
    el.btnTestConnection.disabled = false;
    el.btnTestConnection.textContent = "Probar conexión y cargar modelos";
  }
}

async function handleSaveSettings() {
  const meta = state.catalog.find((p) => p.id === state.draftProvider);
  const apiKey = el.inputApiKey.value.trim();
  const baseUrl = el.inputBaseUrl.value.trim();
  const model = (el.settingsModelSelect.value || "").trim();
  if (meta && meta.requires_api_key && !apiKey) {
    el.testStatus.textContent = `Ingresa tu API Key de ${meta.name} para continuar.`;
    el.testStatus.className = "test-status err";
    return;
  }
  if (!model || model === "Sin modelos") {
    el.testStatus.textContent = "Pulsa «Probar conexión y cargar modelos» para elegir un modelo válido.";
    el.testStatus.className = "test-status err";
    return;
  }
  const cachedModels = Array.from(el.settingsModelSelect.options)
    .map((o) => o.value)
    .filter((v) => v && v !== "Sin modelos");
  try {
    const res = await apiPost("/api/settings/save", {
      active_provider: state.draftProvider,
      api_key: apiKey,
      base_url: baseUrl,
      model,
      models_cache: cachedModels,
    });
    state.config = res.config;
    applyConfigToUI();
    closeSettingsModal();
    showToast("Configuración guardada", "ok");
  } catch (err) {
    showToast("No se pudo guardar: " + err.message, "err");
  }
}

async function handleConfigureMcp() {
  el.btnConfigureMcp.disabled = true;
  try {
    const res = await apiPost("/api/agent/configure-mcp");
    showToast(res.message || "MCP configurado", res.ok ? "ok" : "err");
    await refreshAgentStatusData();
  } catch (err) {
    showToast("Error al configurar MCP: " + err.message, "err");
  } finally {
    el.btnConfigureMcp.disabled = false;
  }
}

/* ================= EVENTOS GLOBALES ================= */
let dragCounter = 0;
let resizeTimer = null;

function autoResizeTextarea() {
  el.promptInput.style.height = "auto";
  el.promptInput.style.height = Math.min(el.promptInput.scrollHeight, 140) + "px";
}

function clampPopoverToWindow(popEl) {
  if (!popEl || popEl.classList.contains("hidden")) return;
  popEl.style.left = "0px";
  popEl.style.right = "auto";
  const rect = popEl.getBoundingClientRect();
  const vw = window.innerWidth || 540;
  if (rect.right > vw - 10) {
    const shift = rect.right - (vw - 10);
    popEl.style.left = `${Math.max(-rect.left + 10, -shift)}px`;
  }
}

async function handleRunDiagnostics() {
  if (!el.btnRunDiagnostics || !el.diagnosticsResults) return;
  el.btnRunDiagnostics.disabled = true;
  el.btnRunDiagnostics.textContent = "Revisando AutoCAD, MCP e IAs...";
  try {
    const res = await apiGet("/api/system/diagnostics", 12000);
    el.diagnosticsResults.innerHTML = "";
    const checks = res.checks || [];
    for (const c of checks) {
      const row = document.createElement("div");
      row.className = `diag-item ${c.status || "ok"}`;
      const sym = c.status === "ok" ? "✓" : c.status === "warn" ? "!" : "✕";
      row.innerHTML = `
        <span class="diag-icon">${sym}</span>
        <div>
          <div class="diag-title">${escapeHtml(c.title)}</div>
          <div class="diag-detail">${escapeHtml(c.detail)}</div>
        </div>
      `;
      el.diagnosticsResults.appendChild(row);
    }
    el.diagnosticsResults.classList.remove("hidden");
    showToast(res.all_ok ? "Todo conectado y listo para trabajar" : "Diagnóstico completado (revisa los avisos)", res.all_ok ? "ok" : "");
  } catch (err) {
    showToast("Error ejecutando diagnóstico: " + err.message, "err");
  } finally {
    el.btnRunDiagnostics.disabled = false;
    el.btnRunDiagnostics.textContent = "Ejecutar diagnóstico rápido (AutoCAD + IA)";
  }
}

function bindEvents() {
  // Pestañas superiores Multi-IA
  el.aiTabs.querySelectorAll(".ai-tab").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab, true));
  });

  el.btnHome.addEventListener("click", () => switchTab("welcome", true));
  el.btnNotes.addEventListener("click", openNotesModal);
  el.btnCloseNotes.addEventListener("click", closeNotesModal);
  el.btnCancelNotes.addEventListener("click", closeNotesModal);
  el.btnSaveNotes.addEventListener("click", handleSaveNotes);

  el.btnSettings.addEventListener("click", openSettingsModal);
  el.btnCloseSettings.addEventListener("click", closeSettingsModal);
  el.btnCancelSettings.addEventListener("click", closeSettingsModal);
  el.btnSaveSettings.addEventListener("click", handleSaveSettings);
  el.btnTestConnection.addEventListener("click", handleTestConnection);
  el.btnConfigureMcp.addEventListener("click", handleConfigureMcp);
  el.btnRunDiagnostics.addEventListener("click", handleRunDiagnostics);

  el.toast.addEventListener("click", () => el.toast.classList.add("hidden"));

  // Selector de idioma (ES / EN) en pantalla de inicio y Configuración
  for (const btn of [el.btnLangEs, el.btnLangEn, el.btnSettingsLangEs, el.btnSettingsLangEn]) {
    if (btn) {
      btn.addEventListener("click", () => handleChangeLanguage(btn.dataset.lang || "es"));
    }
  }

  // Botón de repositorio en GitHub (se muestra automáticamente cuando GITHUB_REPO está configurado)
  if (el.btnWelcomeGithub) {
    el.btnWelcomeGithub.addEventListener("click", async () => {
      if (!state.githubRepoUrl) return;
      try {
        const res = await apiPost("/api/system/open-url", { url: state.githubRepoUrl });
        showToast(res.message || "GitHub", res.ok ? "ok" : "err");
      } catch (err) {
        showToast(err.message, "err");
      }
    });
  }

  // Desplazamiento horizontal suave con la rueda del ratón sobre las pestañas Multi-IA
  if (el.aiTabs) {
    el.aiTabs.addEventListener("wheel", (e) => {
      if (Math.abs(e.deltaY) > 0 && el.aiTabs.scrollWidth > el.aiTabs.clientWidth) {
        e.preventDefault();
        el.aiTabs.scrollLeft += e.deltaY;
      }
    }, { passive: false });
  }

  // Cerrar modales haciendo clic fuera del cuadro o pulsando Escape
  el.notesModal.addEventListener("click", (e) => {
    if (e.target === el.notesModal) closeNotesModal();
  });
  el.settingsModal.addEventListener("click", (e) => {
    if (e.target === el.settingsModal) closeSettingsModal();
  });
  window.addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    if (!el.notesModal.classList.contains("hidden")) {
      closeNotesModal();
    } else if (!el.settingsModal.classList.contains("hidden")) {
      closeSettingsModal();
    } else if (!el.historyDrawer.classList.contains("hidden")) {
      closeDrawer();
    } else {
      closeAllPopovers();
    }
  });

  // Helper centralizado para que ningún menú flotante quede superpuesto con otro
  function closeAllPopovers(exceptEl = null) {
    for (const pop of [
      el.permPopover,
      el.cliModelPopover,
      el.apiModelPopover,
      el.cliActionsPopover,
      el.apiActionsPopover,
      el.backupPopover,
    ]) {
      if (pop && pop !== exceptEl) pop.classList.add("hidden");
    }
  }

  // Controles de la vista CLI embebida
  el.btnCliRestart.addEventListener("click", async () => {
    const cliId = state.activeTab;
    if (!CLI_TAB_META[cliId]) return;
    el.btnCliRestart.disabled = true;
    try {
      await refreshAgentStatusData();
      if (state.activeTab !== cliId) return;
      const ok = await activateCliTab(cliId, true);
      if (ok) showToast("Sesión reiniciada", "ok");
    } catch (err) {
      showToast("Error al reiniciar: " + err.message, "err");
    } finally {
      el.btnCliRestart.disabled = false;
    }
  });

  el.btnCliStop.addEventListener("click", async () => {
    const cliId = state.activeTab;
    if (!CLI_TAB_META[cliId]) return;
    try {
      await apiPost("/api/pty/stop", { cli_id: cliId });
      state.ptyAlive[cliId] = false;
      if (state.terminals[cliId]) state.terminals[cliId].term.reset();
      renderTabsMetadata();
      showToast("Sesión cerrada");
      switchTab("welcome", true);
    } catch (err) {
      showToast("No se pudo cerrar la sesión: " + err.message, "err");
    }
  });

  el.btnCliInstallHere.addEventListener("click", handleInstallCurrentCli);
  el.btnCliCopyInstall.addEventListener("click", async () => {
    try {
      const text = el.installCliCmd.textContent || "";
      await navigator.clipboard.writeText(text);
      showToast(text.startsWith("https://") ? "Enlace copiado" : "Comando copiado", "ok");
    } catch {}
  });
  el.btnCliRecheck.addEventListener("click", async () => {
    const cliId = state.activeTab;
    await refreshAgentStatusData();
    if (CLI_TAB_META[cliId] && state.activeTab === cliId) {
      await activateCliTab(cliId, false);
    }
  });

  el.btnCliCapture.addEventListener("click", async () => {
    const cliId = state.activeTab;
    if (!CLI_TAB_META[cliId]) return;
    if (!state.ptyAlive[cliId]) {
      showToast("Inicia primero la sesión de esta IA antes de insertar una captura.", "err");
      return;
    }
    el.btnCliCapture.disabled = true;
    try {
      const res = await apiPost("/api/pty/inject-capture", { cli_id: cliId });
      showToast(res.message, res.ok ? "ok" : "err");
      if (state.terminals[cliId] && state.activeTab === cliId) state.terminals[cliId].term.focus();
    } catch (err) {
      showToast("No se pudo capturar la vista: " + err.message, "err");
    } finally {
      el.btnCliCapture.disabled = false;
    }
  });

  el.btnCliAttach.addEventListener("click", async () => {
    const cliId = state.activeTab;
    if (!CLI_TAB_META[cliId]) return;
    if (!state.ptyAlive[cliId]) {
      showToast("Inicia primero la sesión de esta IA antes de adjuntar archivos.", "err");
      return;
    }
    el.btnCliAttach.disabled = true;
    try {
      const res = await apiPost("/api/pty/inject-files", { cli_id: cliId }, 300000);
      if (res.message) showToast(res.message, res.ok ? "ok" : "err");
      if (state.terminals[cliId] && state.activeTab === cliId) state.terminals[cliId].term.focus();
    } catch (err) {
      showToast("No se pudo abrir el selector: " + err.message, "err");
    } finally {
      el.btnCliAttach.disabled = false;
    }
  });

  el.btnCliMcpSync.addEventListener("click", handleConfigureMcp);

  el.btnUpdateBadge.addEventListener("click", async () => {
    if (!latestUpdateUrl) return;
    try {
      const res = await apiPost("/api/system/open-url", { url: latestUpdateUrl });
      showToast(res.message || "Abriendo página de actualización...", res.ok ? "ok" : "err");
    } catch (err) {
      showToast("No se pudo abrir el enlace: " + err.message, "err");
    }
  });

  el.btnCliActions.addEventListener("click", (e) => {
    e.stopPropagation();
    closeAllPopovers(el.cliActionsPopover);
    el.cliActionsPopover.classList.toggle("hidden");
    clampPopoverToWindow(el.cliActionsPopover);
  });

  el.btnApiActions.addEventListener("click", (e) => {
    e.stopPropagation();
    closeAllPopovers(el.apiActionsPopover);
    el.apiActionsPopover.classList.toggle("hidden");
    clampPopoverToWindow(el.apiActionsPopover);
  });

  el.btnCliModel.addEventListener("click", (e) => {
    e.stopPropagation();
    closeAllPopovers(el.cliModelPopover);
    renderCliModelPopover(state.activeTab);
    el.cliModelPopover.classList.toggle("hidden");
    clampPopoverToWindow(el.cliModelPopover);
  });

  el.btnApiModel.addEventListener("click", (e) => {
    e.stopPropagation();
    closeAllPopovers(el.apiModelPopover);
    el.apiModelPopover.classList.toggle("hidden");
    clampPopoverToWindow(el.apiModelPopover);
  });

  el.btnCliPermissions.addEventListener("click", (e) => {
    e.stopPropagation();
    closeAllPopovers(el.permPopover);
    el.permPopover.classList.toggle("hidden");
    clampPopoverToWindow(el.permPopover);
  });
  el.btnPermAuto.addEventListener("click", () => handleSelectCliPermission("auto"));
  el.btnPermAsk.addEventListener("click", () => handleSelectCliPermission("ask"));
  document.addEventListener("click", (e) => {
    if (!el.permPopover.classList.contains("hidden") && !el.permPopoverWrap.contains(e.target)) {
      el.permPopover.classList.add("hidden");
    }
    if (!el.cliModelPopover.classList.contains("hidden") && !el.cliModelPopoverWrap.contains(e.target)) {
      el.cliModelPopover.classList.add("hidden");
    }
    if (!el.apiModelPopover.classList.contains("hidden") && !el.apiModelPopoverWrap.contains(e.target)) {
      el.apiModelPopover.classList.add("hidden");
    }
    if (!el.cliActionsPopover.classList.contains("hidden") && !el.cliActionsPopoverWrap.contains(e.target)) {
      el.cliActionsPopover.classList.add("hidden");
    }
    if (!el.apiActionsPopover.classList.contains("hidden") && !el.apiActionsPopoverWrap.contains(e.target)) {
      el.apiActionsPopover.classList.add("hidden");
    }
    if (!el.backupPopover.classList.contains("hidden") && !el.backupPopoverWrap.contains(e.target)) {
      el.backupPopover.classList.add("hidden");
    }
  });

  el.btnCliNew.addEventListener("click", async () => {
    const cliId = state.activeTab;
    if (!CLI_TAB_META[cliId]) return;
    const ok = await activateCliTab(cliId, true);
    if (ok) showToast("Nuevo chat iniciado", "ok");
  });

  // Ajustar terminal automáticamente al redimensionar la ventana flotante
  window.addEventListener("resize", () => {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(fitActiveTerminal, 100);
  });

  // Pin inteligente 3 modos
  el.btnPin.addEventListener("click", async () => {
    const cur = (state.config && state.config.pin_mode) || "auto";
    const order = ["auto", "always", "off"];
    const nextMode = order[(order.indexOf(cur) + 1) % order.length];
    try {
      const res = await apiPost("/api/window/pin", { mode: nextMode });
      if (res.config) state.config = res.config;
      updatePinUI(res.pin_mode);
      const labels = {
        auto: "Pin: Solo visible sobre AutoCAD",
        always: "Pin: Siempre visible sobre todo",
        off: "Pin desactivado (ventana normal)",
      };
      showToast(labels[res.pin_mode] || "Modo de ventana actualizado");
    } catch (err) {
      showToast("No se pudo cambiar el modo de ventana: " + err.message, "err");
    }
  });

  // AutoCAD status & Deshacer
  el.cadStatusGroup.addEventListener("click", () => refreshCadStatus(false));
  el.btnBackupCad.addEventListener("click", (e) => {
    e.stopPropagation();
    closeAllPopovers(el.backupPopover);
    el.backupPopover.classList.toggle("hidden");
  });

  el.btnBackupNow.addEventListener("click", async () => {
    el.backupPopover.classList.add("hidden");
    try {
      showToast("Creando respaldo del plano...");
      const res = await apiPost("/api/cad/backup", {}, 15000);
      showToast(res.message, res.ok ? "ok" : "err");
    } catch (err) {
      showToast("Error al crear respaldo: " + err.message, "err");
    }
  });

  el.btnOpenBackups.addEventListener("click", async () => {
    el.backupPopover.classList.add("hidden");
    try {
      const res = await apiPost("/api/system/open-backups", {});
      showToast(res.message, res.ok ? "ok" : "err");
    } catch (err) {
      showToast("No se pudo abrir la carpeta: " + err.message, "err");
    }
  });

  el.btnUndoCad.addEventListener("click", async () => {
    try {
      const res = await apiPost("/api/cad/undo");
      showToast(res.message, res.ok ? "ok" : "err");
      if (res.ok) refreshCadStatus(true);
    } catch (err) {
      showToast("Error al deshacer: " + err.message, "err");
    }
  });

  // Chat API controls
  el.btnHistory.addEventListener("click", openDrawer);
  el.btnCloseDrawer.addEventListener("click", closeDrawer);
  el.drawerBackdrop.addEventListener("click", closeDrawer);
  el.btnNewChat.addEventListener("click", startNewChat);
  el.btnDrawerNewChat.addEventListener("click", startNewChat);

  el.btnToggleKey.addEventListener("click", () => {
    const hidden = el.inputApiKey.type === "password";
    el.inputApiKey.type = hidden ? "text" : "password";
    el.btnToggleKey.textContent = hidden ? "Ocultar" : "Ver";
  });

  document.querySelectorAll(".pill-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      el.inputBaseUrl.value = btn.dataset.url || "";
    });
  });

  el.liveModelSelect.addEventListener("change", async () => {
    const newModel = el.liveModelSelect.value;
    if (!newModel) return;
    try {
      const res = await apiPost("/api/settings/model", { model: newModel });
      if (res.config) state.config = res.config;
      applyConfigToUI();
      showToast(`Modelo activo: ${newModel}`);
    } catch (err) {
      applyConfigToUI();
      showToast("No se pudo cambiar el modelo: " + err.message, "err");
    }
  });

  el.chkPreviewMode.addEventListener("change", async () => {
    const enabled = el.chkPreviewMode.checked;
    el.previewPill.classList.toggle("active", enabled);
    try {
      const res = await apiPost("/api/settings/preview", { enabled });
      if (res.config) state.config = res.config;
      showToast(enabled ? "Modo vista previa activado" : "Dibujo automático activado");
    } catch (err) {
      el.chkPreviewMode.checked = !enabled;
      el.previewPill.classList.toggle("active", !enabled);
      showToast("No se pudo guardar el modo vista previa: " + err.message, "err");
    }
  });

  el.chkAgentVerify.addEventListener("change", async () => {
    const enabled = el.chkAgentVerify.checked;
    el.verifyPill.classList.toggle("active", enabled);
    try {
      const res = await apiPost("/api/settings/agent-verify", { enabled });
      if (res.config) state.config = res.config;
      showToast(enabled ? "Auto-verificación visual activada" : "Auto-verificación desactivada");
    } catch (err) {
      el.chkAgentVerify.checked = !enabled;
      el.verifyPill.classList.toggle("active", !enabled);
      showToast("No se pudo guardar la auto-verificación: " + err.message, "err");
    }
  });

  el.btnAttach.addEventListener("click", openAttachDialog);
  el.btnCaptureCad.addEventListener("click", handleCaptureCadView);
  el.btnSend.addEventListener("click", handleSend);

  el.promptInput.addEventListener("input", autoResizeTextarea);
  el.promptInput.addEventListener("keydown", (ev) => {
    if (ev.key === "Enter" && !ev.shiftKey) {
      ev.preventDefault();
      handleSend();
    }
  });

  document.querySelectorAll(".suggestion-card").forEach((card) => {
    card.addEventListener("click", () => {
      el.promptInput.value = card.dataset.prompt || "";
      autoResizeTextarea();
      el.promptInput.focus();
    });
  });

  // Ctrl+V inteligente en fase CAPTURE (intercepta imágenes antes de que xterm.js llame stopPropagation!)
  window.addEventListener("paste", async (e) => {
    // Nunca interceptar si hay un modal abierto
    if (
      !el.notesModal.classList.contains("hidden") ||
      !el.settingsModal.classList.contains("hidden")
    ) {
      return;
    }

    const activeEl = document.activeElement;
    const isXtermHelper = Boolean(activeEl && activeEl.classList && activeEl.classList.contains("xterm-helper-textarea"));
    const isNormalInput = Boolean(
      activeEl &&
      !isXtermHelper &&
      (activeEl.tagName === "INPUT" || activeEl.tagName === "TEXTAREA" || activeEl.isContentEditable)
    );

    const items = e.clipboardData ? Array.from(e.clipboardData.items || []) : [];
    // Extraer TODOS los objetos File síncronamente antes de cualquier await (Chromium invalida DataTransfer tras await)
    const imgFiles = items
      .filter((it) => it.type && it.type.startsWith("image/"))
      .map((it) => it.getAsFile())
      .filter(Boolean);

    // 1) Pestaña CLI embebida (Gemini / ChatGPT / Claude / OpenCode)
    if (CLI_TAB_META[state.activeTab] && state.ptyAlive[state.activeTab]) {
      if (isNormalInput) return;
      const cliId = state.activeTab;
      if (imgFiles.length > 0) {
        e.preventDefault();
        e.stopPropagation();
        for (const file of imgFiles) {
          const ext = file.type === "image/jpeg" ? ".jpg" : file.type === "image/webp" ? ".webp" : ".png";
          try {
            const b64 = await readFileAsBase64(file);
            const res = await apiPost("/api/pty/inject-image", {
              cli_id: cliId,
              name: `captura${ext}`,
              data_b64: b64,
            });
            showToast(res.message, res.ok ? "ok" : "err");
          } catch (err) {
            showToast("No se pudo pegar la imagen: " + err.message, "err");
          }
        }
        return;
      }
      // Si el foco está dentro de xterm, dejar que xterm maneje el texto nativamente (preserva bracketed-paste y \r)
      if (isXtermHelper) return;
      const text = e.clipboardData ? e.clipboardData.getData("text/plain") : "";
      if (text) {
        e.preventDefault();
        const entry = state.terminals[cliId];
        if (entry && entry.term) {
          entry.term.paste(text);
        }
      }
      return;
    }

    // 2) Pestaña Chat API: pegar imágenes al portapapeles
    if (state.activeTab === "chat_api" && imgFiles.length > 0) {
      e.preventDefault();
      for (const file of imgFiles) {
        const ext = file.type === "image/jpeg" ? ".jpg" : file.type === "image/webp" ? ".webp" : ".png";
        const fname = `captura_pegada_${Date.now()}${ext}`;
        try {
          const b64 = await readFileAsBase64(file);
          const res = await apiPost("/api/attachments/upload", { name: fname, data_b64: b64 });
          if (res.ok && res.attachment) {
            state.pendingAttachments.push(res.attachment);
            renderPendingAttachments();
            showToast("Imagen pegada desde el portapapeles", "ok");
          } else {
            showToast(res.error || "No se pudo adjuntar la imagen.", "err");
          }
        } catch (err) {
          showToast("No se pudo pegar la imagen: " + err.message, "err");
        }
      }
    }
  }, true);

  // Drag & Drop (solo archivos reales; funciona en Chat API y pestaña CLI activa)
  window.addEventListener("dragenter", (e) => {
    const types = e.dataTransfer ? Array.from(e.dataTransfer.types || []) : [];
    if (!types.includes("Files")) return;
    e.preventDefault();
    dragCounter++;
    el.dropOverlay.classList.remove("hidden");
  });

  window.addEventListener("dragover", (e) => {
    const types = e.dataTransfer ? Array.from(e.dataTransfer.types || []) : [];
    if (!types.includes("Files")) return;
    e.preventDefault();
  });

  window.addEventListener("dragleave", (e) => {
    if (dragCounter === 0) return;
    e.preventDefault();
    dragCounter = Math.max(0, dragCounter - 1);
    if (dragCounter === 0) el.dropOverlay.classList.add("hidden");
  });

  window.addEventListener("drop", async (e) => {
    const files = e.dataTransfer ? Array.from(e.dataTransfer.files || []) : [];
    dragCounter = 0;
    el.dropOverlay.classList.add("hidden");
    if (!files.length) return;
    e.preventDefault();

    if (CLI_TAB_META[state.activeTab]) {
      const cliId = state.activeTab;
      if (!state.ptyAlive[cliId]) {
        showToast("Inicia primero la sesión de esta IA antes de arrastrar imágenes.", "err");
        return;
      }
      for (const file of files) {
        const lower = (file.name || "").toLowerCase();
        if (lower.endsWith(".png") || lower.endsWith(".jpg") || lower.endsWith(".jpeg") || lower.endsWith(".webp")) {
          try {
            const b64 = await readFileAsBase64(file);
            const res = await apiPost("/api/pty/inject-image", { cli_id: cliId, name: file.name, data_b64: b64 });
            showToast(res.message, res.ok ? "ok" : "err");
          } catch (err) {
            showToast("Error al enviar imagen: " + err.message, "err");
          }
        } else {
          showToast("Para archivos PDF/DWG en el agente CLI usa el botón «Imagen / Archivo...».", "err");
        }
      }
      return;
    }

    if (state.activeTab !== "chat_api") {
      showToast("Abre primero una pestaña de IA (Gemini, OpenCode, Claude, ChatGPT o Chat API) para soltar archivos.", "err");
      return;
    }

    for (const file of files) {
      const lower = (file.name || "").toLowerCase();
      if (lower.endsWith(".dwg") || lower.endsWith(".dxf")) {
        showToast(`Para insertar ${file.name} con su ruta exacta, usa el botón «Adjuntar».`, "err");
        continue;
      }
      try {
        const b64 = await readFileAsBase64(file);
        const res = await apiPost("/api/attachments/upload", { name: file.name, data_b64: b64 });
        if (res.ok && res.attachment) {
          state.pendingAttachments.push(res.attachment);
          renderPendingAttachments();
        } else if (res.error) {
          showToast(res.error, "err");
        }
      } catch {
        showToast("Error al leer " + file.name, "err");
      }
    }
  });

  setInterval(() => {
    const cliBusy = Date.now() - (state.lastPtyActivityMs || 0) < 8000;
    if (!state.isSending && !cliBusy) refreshCadStatus(true);
  }, 25000);
}

function readFileAsBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result || ""));
    reader.onerror = reject;
    reader.readAsDataURL(file);
  });
}

document.addEventListener("DOMContentLoaded", initApp);
