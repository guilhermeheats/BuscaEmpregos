use serde::{Deserialize, Serialize};
use serde_json::Value;
use std::io::{BufRead, BufReader, Write};
use std::path::PathBuf;
use std::process::{Child, ChildStdin, ChildStdout, Command, Stdio};
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{Arc, Mutex};
use tauri::{Manager, RunEvent, State};

struct BridgeProcess {
    child: Child,
    stdin: ChildStdin,
    stdout: BufReader<ChildStdout>,
}

struct BridgeInner {
    process: Mutex<Option<BridgeProcess>>,
    next_id: AtomicU64,
}

#[derive(Clone)]
struct BridgeState(Arc<BridgeInner>);

#[derive(Serialize)]
struct RpcRequest<'a> {
    id: u64,
    method: &'a str,
    params: Value,
}

#[derive(Deserialize)]
struct RpcResponse {
    #[allow(dead_code)]
    id: Option<u64>,
    ok: bool,
    result: Option<Value>,
    error: Option<String>,
}

fn resolve_project_root() -> PathBuf {
    if let Ok(explicit) = std::env::var("BUSCA_EMPREGOS_ROOT") {
        let p = PathBuf::from(explicit);
        if p.exists() {
            return p;
        }
    }
    if let Ok(cwd) = std::env::current_dir() {
        if cwd.join("src/busca_empregos/bridge.py").exists() {
            return cwd;
        }
        if let Some(parent) = cwd.parent() {
            if parent.join("src/busca_empregos/bridge.py").exists() {
                return parent.to_path_buf();
            }
        }
    }
    PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .parent()
        .map(|p| p.to_path_buf())
        .unwrap_or_else(|| PathBuf::from("."))
}

fn resolve_python_executable(root: &PathBuf) -> PathBuf {
    if let Ok(explicit) = std::env::var("BUSCA_EMPREGOS_PYTHON") {
        return PathBuf::from(explicit);
    }
    let venv_linux = root.join(".venv/bin/python");
    if venv_linux.exists() {
        return venv_linux;
    }
    let venv_win = root.join(".venv/Scripts/python.exe");
    if venv_win.exists() {
        return venv_win;
    }
    PathBuf::from("python3")
}

fn spawn_bridge() -> Result<BridgeProcess, String> {
    let root = resolve_project_root();
    let python = resolve_python_executable(&root);
    let src_path = root.join("src");

    let mut cmd = Command::new(&python);
    cmd.arg("-m")
        .arg("busca_empregos.bridge")
        .current_dir(&root)
        .env("PYTHONPATH", src_path)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::inherit());

    let mut child = cmd
        .spawn()
        .map_err(|e| format!("Falha ao iniciar núcleo Python ({:?}): {e}", python))?;

    let stdin = child
        .stdin
        .take()
        .ok_or_else(|| "Não foi possível abrir stdin do bridge Python".to_string())?;
    let stdout = child
        .stdout
        .take()
        .ok_or_else(|| "Não foi possível abrir stdout do bridge Python".to_string())?;

    Ok(BridgeProcess {
        child,
        stdin,
        stdout: BufReader::new(stdout),
    })
}

impl BridgeState {
    fn new() -> Self {
        Self(Arc::new(BridgeInner {
            process: Mutex::new(None),
            next_id: AtomicU64::new(1),
        }))
    }

    fn call(&self, method: &str, params: Value) -> Result<Value, String> {
        let mut guard = self
            .0
            .process
            .lock()
            .map_err(|_| "Lock do bridge Python falhou".to_string())?;

        if guard.is_none() {
            *guard = Some(spawn_bridge()?);
        }

        let id = self.0.next_id.fetch_add(1, Ordering::SeqCst);
        let req = RpcRequest { id, method, params };
        let line = serde_json::to_string(&req).map_err(|e| e.to_string())?;

        let proc = guard.as_mut().unwrap();
        if let Err(err) = writeln!(proc.stdin, "{line}").and_then(|_| proc.stdin.flush()) {
            // Reinicia uma vez se o processo filho morreu inesperadamente
            let _ = proc.child.kill();
            *guard = Some(spawn_bridge()?);
            let proc_retry = guard.as_mut().unwrap();
            writeln!(proc_retry.stdin, "{line}")
                .and_then(|_| proc_retry.stdin.flush())
                .map_err(|e| format!("Erro de escrita no bridge ({err}): {e}"))?;
        }

        let proc = guard.as_mut().unwrap();
        let mut resp_line = String::new();
        let bytes = proc
            .stdout
            .read_line(&mut resp_line)
            .map_err(|e| format!("Erro de leitura do bridge Python: {e}"))?;

        if bytes == 0 {
            let _ = proc.child.kill();
            *guard = None;
            return Err("O processo Python encerrou inesperadamente.".to_string());
        }

        let resp: RpcResponse = serde_json::from_str(resp_line.trim())
            .map_err(|e| format!("Resposta inválida do bridge Python: {e}"))?;

        if resp.ok {
            Ok(resp.result.unwrap_or(Value::Null))
        } else {
            Err(resp.error.unwrap_or_else(|| "Erro desconhecido".to_string()))
        }
    }

    fn shutdown(&self) {
        if let Ok(mut guard) = self.0.process.lock() {
            if let Some(mut proc) = guard.take() {
                drop(proc.stdin);
                let _ = proc.child.wait();
            }
        }
    }
}

#[tauri::command]
async fn bridge_call(
    state: State<'_, BridgeState>,
    method: String,
    params: Option<Value>,
) -> Result<Value, String> {
    let bridge = state.inner().clone();
    let payload = params.unwrap_or_else(|| serde_json::json!({}));
    tauri::async_runtime::spawn_blocking(move || bridge.call(&method, payload))
        .await
        .map_err(|e| format!("Falha ao aguardar tarefa do bridge: {e}"))?
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let app = tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_opener::init())
        .manage(BridgeState::new())
        .invoke_handler(tauri::generate_handler![bridge_call])
        .build(tauri::generate_context!())
        .expect("Erro ao construir aplicação Tauri");

    app.run(|app_handle, event| {
        if matches!(event, RunEvent::Exit) {
            let state = app_handle.state::<BridgeState>();
            state.shutdown();
        }
    });
}
