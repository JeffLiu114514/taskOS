use std::error::Error;
use std::fs;
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::Mutex;
use std::thread::sleep;
use std::time::Duration;

use reqwest::blocking::Client;
use tauri::Manager;

const CORE_HOST: &str = "127.0.0.1";
const CORE_PORT: u16 = 8000;
const CORE_HEALTH_URL: &str = "http://127.0.0.1:8000/health";
const TAURI_WEB_ORIGIN: &str = "http://tauri.localhost";
const DEV_WEB_ORIGIN: &str = "http://127.0.0.1:5173";

#[derive(Default)]
pub struct CoreProcessState {
    child: Mutex<Option<Child>>,
}

struct CoreLaunchPlan {
    repo_root: PathBuf,
    core_dir: PathBuf,
    python_path: Option<PathBuf>,
    vault_dir: PathBuf,
    web_origin: &'static str,
    env_name: &'static str,
}

pub fn ensure_core_running(
    app: &tauri::AppHandle,
    state: &CoreProcessState,
) -> Result<(), Box<dyn Error>> {
    if healthcheck() {
        return Ok(());
    }

    let plan = resolve_launch_plan(app)?;
    let mut child_slot = state.child.lock().expect("core child mutex poisoned");
    if child_slot.is_none() {
        *child_slot = Some(spawn_core_process(&plan)?);
    }
    drop(child_slot);

    wait_for_health()?;
    Ok(())
}

pub fn stop_core(state: &CoreProcessState) {
    let mut child_slot = state.child.lock().expect("core child mutex poisoned");
    if let Some(mut child) = child_slot.take() {
        let _ = child.kill();
        let _ = child.wait();
    }
}

fn spawn_core_process(plan: &CoreLaunchPlan) -> Result<Child, Box<dyn Error>> {
    let mut command = if let Some(python_path) = &plan.python_path {
        let mut command = Command::new(python_path);
        command
            .arg("-m")
            .arg("uvicorn")
            .arg("app.main:app")
            .arg("--host")
            .arg(CORE_HOST)
            .arg("--port")
            .arg(CORE_PORT.to_string());
        command
    } else {
        let mut command = Command::new("uv");
        command
            .arg("run")
            .arg("uvicorn")
            .arg("app.main:app")
            .arg("--host")
            .arg(CORE_HOST)
            .arg("--port")
            .arg(CORE_PORT.to_string())
            .env("UV_CACHE_DIR", plan.repo_root.join(".uv-cache"));
        command
    };

    command
        .current_dir(&plan.core_dir)
        .env("TASKOS_ENV", plan.env_name)
        .env("TASKOS_REPO_ROOT", &plan.repo_root)
        .env("TASKOS_VAULT_DIR", &plan.vault_dir)
        .env("TASKOS_WEB_ORIGIN", plan.web_origin)
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null());

    Ok(command.spawn()?)
}

fn resolve_launch_plan(app: &tauri::AppHandle) -> Result<CoreLaunchPlan, Box<dyn Error>> {
    if cfg!(debug_assertions) {
        let repo_root = repo_root_from_manifest_dir()?;
        let core_dir = repo_root.join("services").join("core");
        return Ok(CoreLaunchPlan {
            repo_root: repo_root.clone(),
            core_dir: core_dir.clone(),
            python_path: resolve_python_path(&core_dir),
            vault_dir: repo_root.join(".local"),
            web_origin: DEV_WEB_ORIGIN,
            env_name: "development",
        });
    }

    let resource_root = app.path().resource_dir()?;
    let core_dir = find_bundled_core_dir(&resource_root)?;
    let repo_root = core_dir
        .parent()
        .and_then(|path| path.parent())
        .ok_or("Unable to derive bundled TaskOS root from the core directory")?
        .to_path_buf();
    Ok(CoreLaunchPlan {
        repo_root,
        core_dir: core_dir.clone(),
        python_path: resolve_python_path(&core_dir),
        vault_dir: app.path().app_data_dir()?,
        web_origin: TAURI_WEB_ORIGIN,
        env_name: "production",
    })
}

fn repo_root_from_manifest_dir() -> Result<PathBuf, Box<dyn Error>> {
    let manifest_dir = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
    Ok(manifest_dir
        .join("..")
        .join("..")
        .join("..")
        .canonicalize()?)
}

fn resolve_python_path(core_dir: &Path) -> Option<PathBuf> {
    let candidates = if cfg!(target_os = "windows") {
        vec![core_dir.join(".venv").join("Scripts").join("python.exe")]
    } else {
        vec![
            core_dir.join(".venv").join("bin").join("python"),
            core_dir.join(".venv").join("bin").join("python3"),
        ]
    };
    candidates.into_iter().find(|candidate| candidate.exists())
}

fn find_bundled_core_dir(resource_root: &Path) -> Result<PathBuf, Box<dyn Error>> {
    let direct = resource_root.join("services").join("core");
    if direct.join("app").join("main.py").exists() {
        return Ok(direct);
    }

    let mut stack = vec![resource_root.to_path_buf()];
    while let Some(current) = stack.pop() {
        for entry in fs::read_dir(&current)? {
            let entry = entry?;
            if !entry.file_type()?.is_dir() {
                continue;
            }

            let path = entry.path();
            if path.file_name().and_then(|value| value.to_str()) == Some("core")
                && path.join("app").join("main.py").exists()
            {
                return Ok(path);
            }

            stack.push(path);
        }
    }

    Err("Unable to locate bundled TaskOS core resources".into())
}

fn wait_for_health() -> Result<(), Box<dyn Error>> {
    for _ in 0..40 {
        if healthcheck() {
            return Ok(());
        }
        sleep(Duration::from_millis(250));
    }
    Err("TaskOS core did not become healthy within 10 seconds".into())
}

fn healthcheck() -> bool {
    Client::builder()
        .timeout(Duration::from_millis(350))
        .build()
        .and_then(|client| client.get(CORE_HEALTH_URL).send())
        .map(|response| response.status().is_success())
        .unwrap_or(false)
}
