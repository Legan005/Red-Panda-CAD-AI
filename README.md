<p align="center">
  <img src="assets/banner.png" alt="Red Panda CAD AI — Open Source AI Assistant for AutoCAD" width="100%" />
</p>

<h1 align="center">Red Panda CAD AI Assistant</h1>

<p align="center">
  <strong>Asistente de Inteligencia Artificial Open Source integrado en tiempo real dentro de AutoCAD</strong><br/>
  <strong>Free &amp; Open Source AI Assistant integrated directly inside AutoCAD (ES / EN)</strong>
</p>

<p align="center">
  <a href="https://github.com/Legan005/Red-Panda-CAD-AI/releases/latest">
    <img src="https://img.shields.io/github/v/release/Legan005/Red-Panda-CAD-AI?label=Download%20%2F%20Descargar&color=dc2626&style=for-the-badge" alt="Latest Release" />
  </a>
  <a href="LICENSE">
    <img src="https://img.shields.io/badge/License-MIT-22c55e?style=for-the-badge" alt="MIT License" />
  </a>
  <img src="https://img.shields.io/badge/AutoCAD-2019--2027-ef4444?style=for-the-badge" alt="AutoCAD 2019-2027" />
  <img src="https://img.shields.io/badge/Platform-Windows%2010%2F11-27272a?style=for-the-badge" alt="Windows 10/11" />
  <img src="https://img.shields.io/badge/Languages-ES%20%7C%20EN-3f3f46?style=for-the-badge" alt="Spanish and English" />
</p>

<p align="center">
  <a href="#-español">🇪🇸 Español</a> &nbsp;·&nbsp;
  <a href="#-english">🇬🇧 English</a> &nbsp;·&nbsp;
  <a href="https://github.com/Legan005/Red-Panda-CAD-AI/releases/latest">⬇️ Descargar Instalador / Download Setup</a> &nbsp;·&nbsp;
  <a href="https://github.com/Legan005/Red-Panda-CAD-AI/issues">💬 Comentarios y Soporte / Feedback &amp; Issues</a>
</p>

---

## 🇪🇸 Español

**Red Panda CAD AI Assistant** es un plugin gratuito y de código abierto creado por **Legan** para conectar **AutoCAD** en tiempo real con **Gemini, ChatGPT, Claude, OpenCode y modelos locales (Ollama / LM Studio)**.

Se integra directamente en la barra superior de AutoCAD (pestaña **Red Panda AI** + **Add-ins / Complementos**) y mediante el comando **`REDPANDA`** — **sin llenar tu Escritorio de accesos directos** y **sin ocupar espacio en la barra de tareas de Windows** (se minimiza y cierra automáticamente junto con AutoCAD).

### ⬇️ Descarga e instalación en 1 clic (Windows + AutoCAD 2019–2027)

1. Descarga **`RedPanda_CAD_AI_Setup.exe`** desde [**Releases (última versión)**](https://github.com/Legan005/Red-Panda-CAD-AI/releases/latest).
2. Ejecútalo y pulsa **«Instalar en AutoCAD»** *(no requiere permisos de administrador ni instalar Python)*.
3. Cierra y vuelve a abrir **AutoCAD** *(si pregunta la primera vez por `redpanda.lsp`, elige **Cargar siempre / Always Load**)*.
4. Haz clic en el botón **Red Panda AI** en la barra superior de AutoCAD o escribe **`REDPANDA`**.

### 🤖 IAs compatibles (tú eliges con tu propia cuenta)

| Proveedor | Cómo se conecta | ¿Requiere API Key? |
|---|---|---|
| **Gemini (Google)** | Tu suscripción de Google / Google AI Pro vía Antigravity CLI | ❌ No |
| **ChatGPT (OpenAI)** | Tu suscripción ChatGPT Plus / Pro vía Codex CLI | ❌ No |
| **Claude (Anthropic)** | Tu suscripción Claude Pro / Max vía Claude Code CLI | ❌ No |
| **OpenCode** | Agente open source con modelos gratuitos y multi-proveedor | ❌ No |
| **Chat API / Ollama Local** | API Keys (Gemini, OpenAI, Claude, OpenRouter) o modelos locales 100 % offline | Opcional / Local |

### ✨ ¿Qué puede hacer dentro de tu plano?

- **Lectura real de tu dibujo abierto:** detecta nombre del `.dwg`, unidades (`INSUNITS`), capas, vista actual, objetos seleccionados, **bloques existentes**, **Layouts** y **atributos de pies de plano / cajetines**.
- **Dibujo 2D/3D y AutoLISP seguro:** incluye 17 funciones arquitectónicas integradas (puertas, ventanas, niveles `N.P.T.`, norte, cortes, ejes, bloques, achurados, cotas y acero de refuerzo), cada acción envuelta en `UNDO` seguro con botón rápido **Deshacer**.
- **Ubicación estratégica automática:** analiza tu plano para colocar cualquier dibujo nuevo en un espacio libre cercano a tu vista actual (sin dibujar a ciegas en `(0, 0)` ni perderse lejos).
- **Inspección visual (`Vista CAD`):** captura automáticamente tu ventana de AutoCAD (ocultando el panel por un instante para no estorbar) para que la IA vea tu plano y verifique su propio trabajo.
- **Control total para arquitectos:**
  - Selector de idioma **`ES | EN`** en vivo (detección automática según Windows).
  - **`Permisos: Sin preguntar / Preguntar`** para modo automático.
  - **`⚡ Acciones ▾`** con 8 tareas arquitectónicas listas en 1 clic.
  - **`Modelo ▾`** para cambiar de modelo en vivo desde cualquier pestaña.
  - **`Respaldo ▾`** para guardar copias rápidas `.dwg` antes de cambios grandes.
  - **Notas de tu despacho** (`notas_ia.md`) sincronizadas con todas tus IAs.
- **100 % privado:** tus cuentas, notas, historial y respaldos viven únicamente en tu PC (`%APPDATA%\AutoCAD_AI_Assistant\`). Nada se envía a servidores propios del plugin.

---

## 🇬🇧 English

**Red Panda CAD AI Assistant** is a free, open-source plugin created by **Legan** that connects **AutoCAD** in real time with **Gemini, ChatGPT, Claude, OpenCode, and local models (Ollama / LM Studio)**.

It integrates natively into AutoCAD's Ribbon (**Red Panda AI** tab + **Add-ins**) and via the **`REDPANDA`** command — **no Desktop clutter** and **no extra Windows Taskbar icon** (it automatically hides, minimizes, and closes in sync with AutoCAD).

### ⬇️ 1-Click Download & Install (Windows + AutoCAD 2019–2027)

1. Download **`RedPanda_CAD_AI_Setup.exe`** from [**Latest Releases**](https://github.com/Legan005/Red-Panda-CAD-AI/releases/latest).
2. Run the installer and click **Install in AutoCAD** *(no admin rights and no Python installation required)*.
3. Restart **AutoCAD** *(if prompted once for `redpanda.lsp`, click **Always Load**)*.
4. Click **Red Panda AI** on AutoCAD's top Ribbon or type **`REDPANDA`**.

### ✨ Key Capabilities

- **Live AutoCAD Context (MCP + COM):** reads active `.dwg`, units (`INSUNITS`), layers, current view, selected geometry, **existing blocks**, **Layouts**, and **title block attributes**.
- **Safe AutoLISP 2D/3D Engine:** built-in architectural helpers (doors, windows, level tags, north arrow, section marks, grid bubbles, blocks, hatches, dimensions, rebar) with undo grouping and instant **Undo** / **Backup** buttons.
- **Smart Empty-Space Placement:** analyzes your active drawing so new drawings are placed cleanly near your current view — never blindly on `(0, 0)` or lost far away.
- **Visual CAD Inspection (`CAD View`):** captures AutoCAD cleanly (temporarily hiding the floating window) so your AI can inspect and self-verify drawings.
- **Bilingual (`ES / EN`) & Multi-AI:** switch between Spanish and English in 1 click, choose your preferred AI (Gemini, ChatGPT, Claude, OpenCode, or API/Local Ollama), and keep studio standards synced across every AI via **Studio Notes**.
- **100% Private:** all credentials, chat history, backups, and notes stay strictly local on your machine (`%APPDATA%\AutoCAD_AI_Assistant\`).

---

## 🛠️ Desarrollo y compilación / Build from Source

Requisitos / Requirements: **Windows 10/11 (64-bit)**, **Python 3.12+**, **AutoCAD**.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

Construir el paquete `.bundle` y el instalador `RedPanda_CAD_AI_Setup.exe`:

```powershell
.\.venv\Scripts\python.exe tools\build_release.py
```

---

## 💬 Comentarios, sugerencias y actualizaciones / Feedback & Updates

- ⭐ Si este plugin te ayuda en tus planos, deja una **estrella (Star)** en el repositorio para enterarte de futuras versiones.
- 🐛 ¿Encontraste un error o tienes una idea? Abre un ticket en [**GitHub Issues**](https://github.com/Legan005/Red-Panda-CAD-AI/issues).

---

## 📄 Licencia / License

Distribuido bajo licencia **MIT** — ver [LICENSE](LICENSE).  
Creado por **Legan** · El logotipo del Panda Rojo es diseño original creado para este proyecto.
