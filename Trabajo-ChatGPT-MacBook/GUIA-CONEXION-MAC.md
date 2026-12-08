# Conectar el MacBook con este espacio de trabajo

Este proyecto está aislado en `Trabajo-ChatGPT-MacBook` dentro del repositorio `Pedro1769/Apps-Personal`.

## Qué permite esta conexión

- GitHub guarda y sincroniza los archivos del proyecto.
- ChatGPT puede leer y modificar archivos del repositorio mediante la conexión de GitHub.
- El MacBook puede descargar los cambios y enviar los suyos mediante Git.

**Límite importante:** conectar GitHub no concede a ChatGPT control remoto del Mac, acceso automático a sus carpetas ni capacidad de ejecutar comandos en él. Los comandos locales los ejecutas tú.

## Paso 1. Comprobar Git en macOS

Abre la aplicación **Terminal** en el Mac y ejecuta:

```bash
git --version
```

Si aparece una versión de Git, continúa con el paso 2.

Si macOS indica que faltan las herramientas de desarrollador, ejecuta:

```bash
xcode-select --install
```

Acepta la instalación, espera a que termine y vuelve a ejecutar `git --version`.

## Paso 2. Descargar el repositorio

Cuando Git esté disponible, ejecuta:

```bash
mkdir -p ~/Proyectos
git clone https://github.com/Pedro1769/Apps-Personal.git ~/Proyectos/Apps-Personal
```

La carpeta exclusiva de este trabajo quedará en:

```text
~/Proyectos/Apps-Personal/Trabajo-ChatGPT-MacBook
```

## Paso 3. Entrar en la carpeta exclusiva

```bash
cd ~/Proyectos/Apps-Personal/Trabajo-ChatGPT-MacBook
pwd
ls -la
```

## Sincronización

Para descargar cambios posteriores:

```bash
cd ~/Proyectos/Apps-Personal
git pull
```

Para enviar cambios hechos en el Mac al repositorio, primero revisa qué cambió:

```bash
git status
```

No ejecutes `git add`, `git commit` o `git push` hasta revisar juntos los archivos que se van a enviar.

## Seguridad

- No guardes contraseñas, tokens, claves API ni datos privados en este repositorio.
- No compartas credenciales en el chat.
- Mantén los archivos de este trabajo dentro de `Trabajo-ChatGPT-MacBook`.
