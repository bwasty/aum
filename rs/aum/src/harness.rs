use aul::session::Session;
use crossterm::event::{
    self, DisableMouseCapture, EnableMouseCapture, Event as TerminalEvent, KeyCode, KeyEventKind,
    KeyModifiers, MouseButton, MouseEventKind,
};
use crossterm::execute;
use ratatui::layout::{Constraint, Direction, Layout};
use ratatui::style::{Color, Modifier, Style};
use ratatui::text::{Line, Span, Text};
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
    let theme = Theme::from_env();
    let width = usize::from(panes[0].width.saturating_sub(2)).max(4);
    let mut lines: Vec<Line> = Vec::new();
    for entry in session.visible_entries() {
        let text = if entry.collapsed {
            format!("{} [+]", entry.text.lines().next().unwrap_or_default())
        } else {
            display(&entry.text)
        };
        let body = theme.body(entry.label, &text);
        if entry.label == "you" {
            // Codex-style: your message is a shaded band across the pane, no label.
            let band = theme.band();
            lines.push(Line::from(Span::styled(" ".repeat(width), band)));
            for (i, row) in wrap(&text, width - 2).into_iter().enumerate() {
                let lead = if i == 0 { "› " } else { "  " };
                let pad = width.saturating_sub(2 + row.width());
                lines.push(Line::from(vec![
                    Span::styled(lead, band.patch(theme.dim())),
                    Span::styled(format!("{row}{}", " ".repeat(pad)), band),
                ]));
            }
            lines.push(Line::from(Span::styled(" ".repeat(width), band)));
        } else {
            let (lead, lead_style) = match entry.label {
                "tool" => ("  ▸ ", theme.dim()),
                "aum" => ("; ", theme.local()),
                "approval" => ("✓ ", theme.approval()),
                _ => ("• ", Style::default()),
            };
            let indent = " ".repeat(lead.width());
            for (i, row) in wrap(&text, width.saturating_sub(lead.width())).into_iter().enumerate() {
                let head = if i == 0 { Span::styled(lead, lead_style) } else { Span::raw(indent.clone()) };
                lines.push(Line::from(vec![head, Span::styled(row, body)]));
            }
        }
        lines.push(Line::default());
    }
    let approving = session.approval().is_some();
    let input_title = if let Some((_, details)) = session.approval() {
        lines.push(Line::from(Span::styled(format!("{} approval", session.agent()), theme.approval())));
        for row in wrap(&display(&details), width) {
            lines.push(Line::from(row));
        }
        "Approval · y / n / ."
    } else if session.active {
        "Running · Ctrl-C interrupts"
    } else {
        "Prompt · Enter sends"
    };
    // Rows are wrapped above (so the bands fill exactly one pane width); no second wrap here.
    let conversation = Paragraph::new(Text::from(lines));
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
            .block(theme.block("Conversation")),
        panes[0],
    );
    frame.render_widget(
        Paragraph::new(display(&session.tasks))
            .wrap(Wrap { trim: false })
            .block(theme.block("Tasks")),
        panes[1],
    );
    let prompt = theme.prompt(input_title, approving, session.active);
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
        .style(theme.status()),
        outer[2],
    );
}

/// Greedy word wrap to `width` display cells (long words are cut); keeps explicit line breaks.
fn wrap(text: &str, width: usize) -> Vec<String> {
    let width = width.max(1);
    let mut rows = Vec::new();
    for para in text.split('\n') {
        let mut row = String::new();
        for word in para.split(' ') {
            let mut word = word.to_string();
            loop {
                let need = if row.is_empty() { word.width() } else { row.width() + 1 + word.width() };
                if need <= width {
                    if !row.is_empty() {
                        row.push(' ');
                    }
                    row.push_str(&word);
                    break;
                }
                if !row.is_empty() {
                    rows.push(std::mem::take(&mut row));
                    continue;
                }
                // a word wider than the row: cut it at the width
                let mut cut = String::new();
                let mut rest = String::new();
                for g in word.graphemes(true) {
                    if rest.is_empty() && cut.width() + g.width() <= width {
                        cut.push_str(g);
                    } else {
                        rest.push_str(g);
                    }
                }
                rows.push(cut);
                word = rest;
                if word.is_empty() {
                    break;
                }
            }
        }
        rows.push(row);
    }
    rows
}

/// The harness colours: the terminal's 16 ANSI colours only, so the user's theme decides the shades
/// (his 2026-12-30, Q1 = 1). NO_COLOR (any value) or AUM_COLOR=0 turns them off.
struct Theme {
    on: bool,
}

impl Theme {
    fn from_env() -> Self {
        let off = std::env::var_os("NO_COLOR").is_some_and(|v| !v.is_empty())
            || std::env::var("AUM_COLOR").is_ok_and(|v| v == "0");
        Self { on: !off }
    }

    fn style(&self, style: Style) -> Style {
        if self.on { style } else { Style::default() }
    }

    /// The shaded band behind your messages (Codex / OpenClaw TUI style); bright black is the lightest
    /// grey the 16-colour palette guarantees.
    fn band(&self) -> Style {
        self.style(Style::default().bg(Color::DarkGray))
    }

    fn dim(&self) -> Style {
        self.style(Style::default().fg(Color::Gray))
    }

    fn local(&self) -> Style {
        self.style(Style::default().fg(Color::Magenta).add_modifier(Modifier::BOLD))
    }

    fn body(&self, label: &str, text: &str) -> Style {
        let head = text.trim_start();
        if head.starts_with("FAIL") || head.contains("Internal error") || head.starts_with("Could not start") {
            self.style(Style::default().fg(Color::Red))
        } else if label == "tool" {
            self.style(Style::default().fg(Color::DarkGray))
        } else {
            Style::default()
        }
    }

    fn approval(&self) -> Style {
        self.style(Style::default().fg(Color::Yellow).add_modifier(Modifier::BOLD))
    }

    fn block<'a>(&self, title: &'a str) -> Block<'a> {
        Block::default()
            .title(Span::styled(title, self.style(Style::default().fg(Color::Reset).add_modifier(Modifier::BOLD))))
            .borders(Borders::ALL)
            .border_style(self.style(Style::default().fg(Color::DarkGray)))
    }

    fn prompt<'a>(&self, title: &'a str, approving: bool, running: bool) -> Block<'a> {
        let (border, title_style) = if approving {
            (Style::default().fg(Color::Yellow), Style::default().fg(Color::Yellow).add_modifier(Modifier::BOLD))
        } else if running {
            (Style::default().fg(Color::DarkGray), Style::default().fg(Color::Yellow))
        } else {
            (Style::default().fg(Color::DarkGray), Style::default().fg(Color::Reset).add_modifier(Modifier::BOLD))
        };
        Block::default()
            .title(Span::styled(title, self.style(title_style)))
            .borders(Borders::ALL)
            .border_style(self.style(border))
    }

    fn status(&self) -> Style {
        self.style(Style::default().fg(Color::Cyan))
    }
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
