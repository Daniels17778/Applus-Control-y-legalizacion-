"use strict";

const { existsSync } = require("node:fs");
const { join, resolve } = require("node:path");
const { spawnSync } = require("node:child_process");

const projectRoot = resolve(__dirname, "..");

function virtualenvPython(directory) {
  return process.platform === "win32"
    ? join(directory, "Scripts", "python.exe")
    : join(directory, "bin", "python");
}

function findPython() {
  const candidates = [];

  // An explicit executable also supports paths containing spaces on Windows.
  // It is a path or command name, never a shell command with extra arguments.
  if (process.env.APPLUS_PYTHON) {
    candidates.push([process.env.APPLUS_PYTHON]);
  } else {
    const environments = [
      process.env.VIRTUAL_ENV,
      join(projectRoot, ".venv"),
      join(projectRoot, "venv"),
    ].filter(Boolean);

    for (const directory of environments) {
      const executable = virtualenvPython(directory);
      if (existsSync(executable)) candidates.push([executable]);
    }

    candidates.push(["python"], ["python3"]);
    if (process.platform === "win32") candidates.push(["py", "-3"]);
  }

  for (const [executable, ...argumentsBeforeCommand] of candidates) {
    const result = spawnSync(
      executable,
      [
        ...argumentsBeforeCommand,
        "-c",
        "import sys; print(sys.executable); sys.exit(0 if sys.version_info >= (3, 12) else 1)",
      ],
      {
        cwd: projectRoot,
        encoding: "utf8",
        timeout: 10000,
        shell: false,
        windowsHide: true,
      },
    );

    if (!result.error && result.status === 0 && result.stdout.trim()) {
      return result.stdout.trim();
    }
  }

  throw new Error(
    "No se encontró Python 3.12 o superior. Activa tu entorno virtual, " +
      "crea .venv o define APPLUS_PYTHON con la ruta al ejecutable de Python.",
  );
}

function runDjango(python, commandArguments) {
  console.log(`\n> python manage.py ${commandArguments.join(" ")}`);
  const result = spawnSync(python, ["manage.py", ...commandArguments], {
    cwd: projectRoot,
    stdio: "inherit",
    shell: false,
    windowsHide: true,
  });

  if (result.error) throw result.error;
  if (result.status !== 0) {
    process.exitCode = result.status || 1;
    throw new Error(
      `manage.py ${commandArguments[0]} falló` +
        (result.signal ? ` (${result.signal}).` : ` (código ${result.status}).`),
    );
  }
}

async function main() {
  // The installed Neon loader validates the local TypeScript policy. It does
  // not contact Neon, deploy services, or require account credentials.
  const { loadConfigFromFile } = await import("@neon/config/v1");
  await loadConfigFromFile({ path: join(projectRoot, "neon.ts") });
  console.log("Configuración local neon.ts validada.");

  const python = findPython();
  console.log(`Python seleccionado: ${python}`);
  runDjango(python, ["check"]);
  runDjango(python, ["collectstatic", "--noinput"]);
  console.log("\nBuild completado: Django validado y archivos estáticos preparados.");
}

main().catch((error) => {
  console.error(`\nBuild fallido: ${error.message}`);
  process.exitCode = process.exitCode || 1;
});
