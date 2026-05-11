# Contributing to EDTE KPI Dashboard

Thank you for your interest in improving the EDTE KPI Dashboard!

## Getting Started

1. Fork the repository
2. Create a feature branch: `git checkout -b feature/your-feature-name`
3. Make your changes
4. Test thoroughly
5. Commit with clear messages
6. Push to your fork
7. Open a Pull Request

## Development Setup

```bash
# Clone your fork
git clone https://github.com/YOUR_USERNAME/EDTE_KPI_Dashboard.git
cd EDTE_KPI_Dashboard

# Install dependencies
pip install -r requirements.txt

# Copy config template
cp config.example.json config.json
# Add your API token to config.json

# Run the dashboard
python edte_dashboard_pyside6_fork_v35_aligned_counts_dates.pyw
```

## Code Style

- Follow PEP 8 guidelines for Python code
- Use type hints where appropriate (Python 3.10+ syntax)
- Keep functions focused and single-purpose
- Document complex logic with comments
- Use descriptive variable names

## Testing Changes

Before submitting a PR, please verify:
- [ ] Dashboard launches without errors
- [ ] All KPI cards display correctly
- [ ] Date range selection works properly
- [ ] Data refreshes successfully
- [ ] Open Projects table populates
- [ ] Responsive layout adapts to different window sizes
- [ ] Fullscreen mode works (F11/Escape)
- [ ] No sensitive data (API tokens, credentials) in commits

## Adding New Metrics

When adding a new metric or sheet:

1. Add sheet definition to `SHEET_DEFINITIONS`
2. Implement data processing in `process_results()`
3. Create UI widget in `MainWindow.build_ui()`
4. Wire data binding in `apply_results()`
5. Update README.md with new metric details
6. Test with real Smartsheet data

## Commit Message Format

Use clear, descriptive commit messages:

```
[Component] Brief description

Longer explanation if needed, including:
- What changed
- Why it changed
- Any breaking changes or migration notes
```

Examples:
```
[UI] Add responsive breakpoint for mobile view
[Data] Fix wash KPI weekend exclusion logic
[Docs] Update installation instructions for Python 3.11
```

## Pull Request Guidelines

- Keep PRs focused on a single feature or fix
- Include screenshots for UI changes
- Reference any related issues
- Ensure all files follow .gitignore rules (no config.json!)
- Update documentation if behavior changes

## Security

- Never commit `config.json` or files with API tokens
- Use `config.example.json` for template changes
- Report security issues privately to the EDTE team
- Keep dependencies updated for security patches

## Questions?

Contact the EDTE team or open an issue for clarification.
