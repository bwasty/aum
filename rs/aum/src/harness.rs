use aul::session::Session;
use crossterm::event::{
    self, DisableMouseCapture, EnableMouseCapture, Event as TerminalEvent, KeyCode, KeyEventKind,
    KeyModifiers, MouseButton, MouseEventKind,
};
use crossterm::execute;
use ratatui::layout::{Constraint, Direction, Layout};
use ratatui::style::{Color, Style};
use ratatui::text::Text;
use ratatui::widgets::{Block, Borders, Paragraph, Wrap};
use std::io::{self, IsTerminal};
use std::time::Duration;
use unicode_segmentation::UnicodeSegmentation;
use unicode_width::UnicodeWidthStr;

fn display(text: &str) -> String {
    text.chars()
        .filter(|c| !c.is_control() || matches!(c, '\n' | '\t'))
        .collect()
}

/// Tasks pane width in percent: drag the border with the mouse, `C-x {` / `C-x }` (Emacs: the
/// conversation, the selected window, gets narrower / wider), or `;split N` / `;split` in the prompt.
const SPLIT_DEFAULT: u16 = 30;
const SPLIT_MIN: u16 = 10;
const SPLIT_MAX: u16 = 80;

fn clamp_split(value: u16) -> u16 {
    value.clamp(SPLIT_MIN, SPLIT_MAX)
}

fn split_file() -> Option<std::path::PathBuf> {
    let base = std::env::var_os("XDG_STATE_HOME")
        .map(std::path::PathBuf::from)
        .or_else(|| std::env::var_os("HOME").map(|h| std::path::PathBuf::from(h).join(".local/state")))?;
    Some(base.join("aum").join("tui-split"))
}

fn load_split() -> u16 {
    split_file()
        .and_then(|p| std::fs::read_to_string(p).ok())
        .and_then(|s| s.trim().parse().ok())
        .map(clamp_split)
        .unwrap_or(SPLIT_DEFAULT)
}

fn save_split(value: u16) {
    if let Some(path) = split_file() {
        if let Some(dir) = path.parent() {
            let _ = std::fs::create_dir_all(dir);
        }
        let _ = std::fs::write(path, value.to_string());
    }
}

/// `;split 40` → Some(40), `;split` → Some(default); anything else → None.
fn split_command(command: &str) -> Option<u16> {
    let rest = command.strip_prefix(";split")?;
    let rest = rest.trim().trim_end_matches('%');
    if rest.is_empty() {
        return Some(SPLIT_DEFAULT);
    }
    rest.parse().ok().map(clamp_split)
}

fn draw(frame: &mut ratatui::Frame, session: &Session, input: &str, scroll: u16, split: u16) {
    let area = frame.area();
    let outer = Layout::vertical([
        Constraint::Min(1),
        Constraint::Length(3),
        Constraint::Length(1),
    ])
    .split(area);
    let panes = Layout::default()
        .direction(Direction::Horizontal)
        .constraints([Constraint::Percentage(100 - split), Constraint::Percentage(split)])
        .split(outer[0]);
    let mut conversation = String::new();
    for entry in session.visible_entries() {
        let text = if entry.collapsed {
            entry.text.lines().next().unwrap_or_default()
        } else {
            &entry.text
        };
        let marker = if entry.collapsed { " [+]" } else { "" };
        conversation.push_str(&format!("{}{marker}  {}\n\n", entry.label, display(text)));
    }
    let input_title = if let Some((_, details)) = session.approval() {
        conversation.push_str(&format!(
            "{} approval\n{}\n",
            session.agent(),
            display(&details)
        ));
        "Approval · y / n / ."
    } else if session.active {
        "Running · Ctrl-C interrupts"
    } else {
        "Prompt · Enter sends"
    };
    let conversation = Paragraph::new(Text::raw(conversation)).wrap(Wrap { trim: false });
    let content_width = panes[0].width.saturating_sub(2);
    let max_scroll = conversation
        .line_count(content_width)
        .saturating_sub(panes[0].height.saturating_sub(2) as usize);
    let offset = u16::try_from(max_scroll)
        .unwrap_or(u16::MAX)
        .saturating_sub(scroll);
    frame.render_widget(
        conversation
            .scroll((offset, 0))
            .block(Block::default().title("Conversation").borders(Borders::ALL)),
        panes[0],
    );
    frame.render_widget(
        Paragraph::new(display(&session.tasks))
            .wrap(Wrap { trim: false })
            .block(Block::default().title("Tasks").borders(Borders::ALL)),
        panes[1],
    );
    let prompt = Block::default().title(input_title).borders(Borders::ALL);
    let input_area = prompt.inner(outer[1]);
    frame.render_widget(prompt, outer[1]);
    if !input_area.is_empty() {
        let input = display(input);
        let mut start = input.len();
        let mut width = 0;
        // Leave one cell for the caret when the input fills the prompt.
        let available = usize::from(input_area.width - 1);
        for (index, grapheme) in input.grapheme_indices(true).rev() {
            let next_width = width + grapheme.width();
            if next_width > available {
                break;
            }
            start = index;
            width = next_width;
        }
        frame.render_widget(Paragraph::new(&input[start..]), input_area);
        frame.set_cursor_position((input_area.x + width as u16, input_area.y));
    }
    frame.render_widget(
        Paragraph::new(format!(
            "{} · {} · {}   |   Shift ↑↓ scroll · Ctrl-O show/hide tool output · drag border to resize · q quit",
            display(&session.cwd.display().to_string()),
            session.agent(),
            display(&session.model)
        ))
        .style(Style::default().fg(Color::Cyan)),
        outer[2],
    );
}

pub fn run(agent: Option<&str>) -> io::Result<()> {
    if !io::stdin().is_terminal() || !io::stdout().is_terminal() {
        return Err(io::Error::other("the harness requires a terminal"));
    }
    let mut session = Session::open(agent)?;
    let mut terminal = ratatui::try_init()?;
    let _ = execute!(io::stdout(), EnableMouseCapture);
    let result = event_loop(&mut terminal, &mut session);
    let _ = execute!(io::stdout(), DisableMouseCapture);
    ratatui::restore();
    result
}

fn event_loop(terminal: &mut ratatui::DefaultTerminal, session: &mut Session) -> io::Result<()> {
    let mut input = String::new();
    let mut scroll: u16 = 0;
    let mut split = load_split();
    let mut dragging = false;
    let mut chord = false; // C-x pressed, waiting for { or }
    loop {
        let approval_before = session.approval_id().cloned();
        session.poll()?;
        if session.approval_id().is_some() && session.approval_id() != approval_before.as_ref() {
            scroll = 0;
        }
        terminal.draw(|frame| draw(frame, session, &input, scroll, split))?;
        if !event::poll(Duration::from_millis(75))? {
            continue;
        }
        match event::read()? {
            TerminalEvent::Mouse(mouse) => {
                let width = terminal.size().map(|s| s.width).unwrap_or(0).max(1);
                // the border column between the panes (ratatui rounds the same way)
                let border = width - width * split / 100;
                match mouse.kind {
                    MouseEventKind::Down(MouseButton::Left)
                        if mouse.column + 1 >= border && mouse.column <= border + 1 =>
                    {
                        dragging = true
                    }
                    MouseEventKind::Drag(MouseButton::Left) if dragging => {
                        split = clamp_split(100 - (u32::from(mouse.column) * 100 / u32::from(width)) as u16);
                    }
                    MouseEventKind::Up(MouseButton::Left) if dragging => {
                        dragging = false;
                        save_split(split);
                    }
                    MouseEventKind::ScrollUp => scroll = scroll.saturating_add(3),
                    MouseEventKind::ScrollDown => scroll = scroll.saturating_sub(3),
                    _ => {}
                }
            }
            TerminalEvent::Key(key) if key.kind != KeyEventKind::Release && chord => {
                chord = false;
                match key.code {
                    KeyCode::Char('}') => split = clamp_split(split.saturating_sub(5)),
                    KeyCode::Char('{') => split = clamp_split(split + 5),
                    _ => {}
                }
                save_split(split);
            }
            TerminalEvent::Key(key) if key.kind != KeyEventKind::Release => match key.code {
                KeyCode::Char('x') if key.modifiers.contains(KeyModifiers::CONTROL) => chord = true,
                KeyCode::Char('v') if key.modifiers.contains(KeyModifiers::CONTROL) => scroll = scroll.saturating_sub(12),
                KeyCode::Char('c') if key.modifiers.contains(KeyModifiers::CONTROL) => {
                    if !session.active {
                        input.clear();
                    }
                    session.interrupt()?;
                }
                KeyCode::Char('d')
                    if key.modifiers.contains(KeyModifiers::CONTROL) && input.is_empty() =>
                {
                    return Ok(())
                }
                KeyCode::Enter => {
                    let command = std::mem::take(&mut input);
                    let command = command.trim();
                    if matches!(command, "q" | "exit") {
                        return Ok(());
                    }
                    if let Some(value) = split_command(command) {
                        split = value;
                        save_split(split);
                        continue;
                    }
                    if command == "clear"
                        || (!command.is_empty() && session.approval_id().is_none())
                    {
                        scroll = 0;
                    }
                    session.submit(command.to_owned())?;
                }
                KeyCode::Char(c)
                    if !key
                        .modifiers
                        .intersects(KeyModifiers::CONTROL | KeyModifiers::ALT) =>
                {
                    input.push(c)
                }
                KeyCode::Backspace => {
                    input.pop();
                }
                // Laptop-friendly: Shift+arrows, Emacs C-v / M-v; PgUp/PgDn and F2 stay as aliases.
                KeyCode::Up if key.modifiers.contains(KeyModifiers::SHIFT) => scroll = scroll.saturating_add(3),
                KeyCode::Down if key.modifiers.contains(KeyModifiers::SHIFT) => scroll = scroll.saturating_sub(3),
                KeyCode::Char('v') if key.modifiers.contains(KeyModifiers::ALT) => scroll = scroll.saturating_add(12),
                KeyCode::PageUp => scroll = scroll.saturating_add(12),
                KeyCode::PageDown => scroll = scroll.saturating_sub(12),
                KeyCode::Char('o') if key.modifiers.contains(KeyModifiers::CONTROL) => session.toggle_visible_tools(),
                KeyCode::F(2) => session.toggle_visible_tools(),
                _ => {}
            },
            _ => {}
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn split_commands() {
        assert_eq!(split_command(";split 40"), Some(40));
        assert_eq!(split_command(";split 40%"), Some(40));
        assert_eq!(split_command(";split"), Some(SPLIT_DEFAULT));
        assert_eq!(split_command(";split 99"), Some(SPLIT_MAX));
        assert_eq!(split_command(";split 1"), Some(SPLIT_MIN));
        assert_eq!(split_command(";s"), None);
        assert_eq!(split_command("split 40"), None);
    }
}
