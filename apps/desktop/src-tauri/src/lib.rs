mod core_process;

use std::error::Error;

use tauri::menu::{Menu, PredefinedMenuItem, SubmenuBuilder};
use tauri::{Manager, RunEvent};

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .manage(core_process::CoreProcessState::default())
        .setup(|app| -> Result<(), Box<dyn Error>> {
            if cfg!(debug_assertions) {
                app.handle().plugin(
                    tauri_plugin_log::Builder::default()
                        .level(log::LevelFilter::Info)
                        .build(),
                )?;
            }

            app.set_menu(build_menu(app.handle())?)?;
            core_process::ensure_core_running(
                app.handle(),
                app.state::<core_process::CoreProcessState>().inner(),
            )?;
            Ok(())
        })
        .on_menu_event(|app, event| match event.id().as_ref() {
            "open-capture" => emit_desktop_event(app, "taskos:open-capture"),
            "open-settings" => emit_desktop_event(app, "taskos:open-settings"),
            "open-logs" => emit_desktop_event(app, "taskos:open-logs"),
            "open-manual" => emit_desktop_event(app, "taskos:open-manual"),
            _ => {}
        })
        .build(tauri::generate_context!())
        .expect("error while building tauri application")
        .run(|app, event| {
            if matches!(event, RunEvent::Exit) {
                core_process::stop_core(app.state::<core_process::CoreProcessState>().inner());
            }
        });
}

fn build_menu(app: &tauri::AppHandle) -> tauri::Result<Menu<tauri::Wry>> {
    let menu = Menu::new(app)?;
    let taskos = SubmenuBuilder::new(app, "TaskOS")
        .text("open-capture", "Capture")
        .text("open-settings", "Open Settings")
        .text("open-logs", "Open Logs")
        .text("open-manual", "Open Manual")
        .separator()
        .item(&PredefinedMenuItem::quit(app, Some("Quit"))?)
        .build()?;
    menu.append(&taskos)?;
    Ok(menu)
}

fn emit_desktop_event(app: &tauri::AppHandle, event_name: &str) {
    if let Some(window) = app.get_webview_window("main") {
        let script = format!("window.dispatchEvent(new Event({event_name:?}));");
        let _ = window.eval(script);
    }
}
