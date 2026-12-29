use crate::session::Session;
use crossterm::event::{self, Event as TerminalEvent, KeyCode, KeyEventKind, KeyModifiers};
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

fn draw(frame: &mut ratatui::Frame, session: &Session, input: &str, scroll: u16) {
    let area = frame.area();
    let outer = Layout::vertical([
        Constraint::Min(1),
        Constraint::Length(3),
        Constraint::Length(1),
    ])
    .split(area);
    let panes = Layout::default()
        .direction(Direction::Horizontal)
        .constraints([Constraint::Percentage(70), Constraint::Percentage(30)])
        .split(outer[0]);
    let mut conversation = String::new();
    for entry in &session.entries {
        let text = if entry.collapsed {
            entry.text.lines().next().unwrap_or_default()
        } else {
            &entry.text
        };
        let marker = if entry.collapsed { " [+]" } else { "" };
        conversation.push_str(&format!("{}{marker}  {}\n\n", entry.label, display(text)));
    }
    let input_title = if let Some((_, details)) = session.approval() {
        conversation.push_str(&format!("Codex approval\n{}\n", display(&details)));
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
            "{} · codex · {}   |   PgUp/PgDn scroll · F2 tools · q quit",
            display(&session.cwd.display().to_string()),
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
    let result = event_loop(&mut terminal, &mut session);
    ratatui::restore();
    result
}

fn event_loop(terminal: &mut ratatui::DefaultTerminal, session: &mut Session) -> io::Result<()> {
    let mut input = String::new();
    let mut scroll: u16 = 0;
    loop {
        let approval_before = session.approval_id().cloned();
        session.poll()?;
        if session.approval_id().is_some() && session.approval_id() != approval_before.as_ref() {
            scroll = 0;
        }
        terminal.draw(|frame| draw(frame, session, &input, scroll))?;
        if !event::poll(Duration::from_millis(75))? {
            continue;
        }
        match event::read()? {
            TerminalEvent::Key(key) if key.kind != KeyEventKind::Release => match key.code {
                KeyCode::Char('c') if key.modifiers.contains(KeyModifiers::CONTROL) => {
                    session.interrupt()?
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
                    if !command.is_empty() && session.approval_id().is_none() {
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
                KeyCode::PageUp => scroll = scroll.saturating_add(12),
                KeyCode::PageDown => scroll = scroll.saturating_sub(12),
                KeyCode::F(2) => {
                    let expand = session
                        .entries
                        .iter()
                        .any(|entry| entry.label == "tool" && entry.collapsed);
                    for entry in session
                        .entries
                        .iter_mut()
                        .filter(|entry| entry.label == "tool")
                    {
                        entry.collapsed = !expand;
                    }
                }
                _ => {}
            },
            _ => {}
        }
    }
}
