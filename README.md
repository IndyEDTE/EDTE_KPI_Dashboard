# EDTE KPI Dashboard

A real-time PySide6-based dashboard for monitoring EDTE manufacturing operations KPIs and open R&D projects from Smartsheet.

## Overview

This dashboard provides a comprehensive view of manufacturing operations across multiple departments:
- **Embroidery Sew Out Requests** - Track sew-out completion times with 24-hour SLA goal
- **Wash Testing** - Monitor wash completion with 1.75-hour SLA goal (weekdays only)
- **Heat Transfer / Inbound Trim** - Track decoration completion with 48-hour SLA goal
- **Sample Production** - Monitor on-time sample delivery against MFG due dates
- **R&D Projects** - View all open R&D projects with status tracking

## Features

### KPI Tracking
- Real-time SLA performance metrics with visual indicators (gold for ≥95%, purple otherwise)
- Date range filtering for historical analysis
- Automatic calculation of completion rates
- Smart filtering (excludes weekends from wash KPI calculations)

### Open Projects Panel
- Live view of all incomplete R&D projects
- Status-based sorting with custom priority
- Shows project title, lead, and current status
- Independent of date range filters

### User Experience
- **Fullscreen Mode**: Optimized for display monitors (F11 to toggle, Escape to exit)
- **Responsive Design**: Adapts layout for different screen sizes
- **Dark Theme**: Professional dark UI with purple and gold accents
- **Interactive Date Selection**: Calendar pickers for easy date range selection
- **Prevents Sleep**: Keeps display active during operation

## Requirements

### Python Dependencies
- Python 3.10+
- PySide6 6.5+

### System Requirements
- Windows OS (uses Windows API for display sleep control)
- Network access to Smartsheet API
- Smartsheet API token with read access to the following sheets:
  - Embroidery Sew Out Request (ID: 6687190416680836)
  - 2024 Wash Grid (ID: 8594546254368644)
  - Heat Transfer (ID: 1328659157018500)
  - SampleProductionTracker (ID: 8319092999382916)
  - R&D Requests (ID: 3736473288632196)

## Installation

1. Clone this repository:
```bash
git clone https://github.com/IndyEDTE/EDTE_KPI_Dashboard.git
cd EDTE_KPI_Dashboard
```

2. Install Python dependencies:
```bash
pip install -r requirements.txt
```

3. Create your configuration file:
```bash
cp config.example.json config.json
```

4. Edit `config.json` and add your Smartsheet API token:
```json
{
  "api_token": "YOUR_SMARTSHEET_API_TOKEN_HERE"
}
```

## Usage

### Running the Dashboard

**Windows (no console window):**
```bash
pythonw edte_dashboard_pyside6_fork_v35_aligned_counts_dates.pyw
```

**All platforms:**
```bash
python edte_dashboard_pyside6_fork_v35_aligned_counts_dates.pyw
```

### Keyboard Shortcuts
- **F11**: Toggle fullscreen mode
- **Escape**: Exit fullscreen (or Alt+F4 to close application)

### Date Range Selection
1. Click on the Start Date picker to select a beginning date
2. Click on the End Date picker to select an ending date
3. Click "Refresh Data" to reload metrics for the selected range

**Note**: The Open R&D Projects panel is not affected by date range filters and always shows current open projects.

## Configuration

### Adjusting Sheet Definitions
The `SHEET_DEFINITIONS` dictionary in the code contains configuration for each tracked sheet:
- `sheet_id`: Smartsheet sheet ID
- `date_filter_columns`: Columns used for date range filtering
- `count_columns`: Columns counted for completion metrics
- `metric_columns`: Columns used for SLA calculations
- `kpi_title` / `kpi_subtitle`: Display text for KPI cards

### Customizing Status Priorities
Edit `STATUS_ORDER` dictionary to adjust the sorting order of R&D project statuses.

### Excluding Statuses
Edit `EXCLUDED_STATUSES` set to add or remove statuses that should be hidden from the Open Projects panel.

## Architecture

### Key Components
- **SmartsheetClient**: Handles API communication with Smartsheet
- **FetchWorker**: Background thread for async data fetching
- **KPIWidget**: Reusable card component for KPI display
- **CountWidget**: Reusable card component for count metrics
- **OpenProjectsModel**: Table model for R&D projects
- **MainWindow**: Main application window with responsive layout

### Data Processing
1. Fetch all sheet data in parallel using QThreadPool
2. Filter rows based on selected date range
3. Calculate completion counts and SLA percentages
4. Sort and filter open projects by status
5. Update UI with processed results

## Security Notes

⚠️ **Important Security Considerations**:
- The `config.json` file contains sensitive API credentials and must not be committed to version control
- API token should have minimum required permissions (read-only access to specific sheets)
- Consider using environment variables or secure credential storage for production deployments
- Regularly rotate API tokens as part of security best practices

## Troubleshooting

### Dashboard Won't Load
- Verify network connectivity to api.smartsheet.com
- Check that your API token is valid and has proper permissions
- Ensure all required sheet IDs are accessible with your token

### Data Not Refreshing
- Click "Refresh Data" button manually
- Check that date range is valid (start date ≤ end date)
- Review console output for API errors

### Display Goes to Sleep
- The application attempts to prevent system sleep, but check your Windows power settings
- Ensure the application window remains in focus
- Some enterprise power policies may override application-level keep-awake requests

### KPI Shows "—"
- This indicates no data was found in the selected date range
- Try expanding the date range or checking if data exists in the Smartsheet

## Development

### Code Structure
```
edte_dashboard_pyside6_fork_v35_aligned_counts_dates.pyw
├── Data Models (SmartsheetClient, OpenProject)
├── Workers (FetchWorker, FetchSignals)
├── UI Components (KPIWidget, CountWidget, ChipButton, CardFrame)
├── Main Window (MainWindow)
└── Processing Logic (process_results, parse_date, etc.)
```

### Adding New Metrics
1. Add sheet definition to `SHEET_DEFINITIONS`
2. Add processing logic in `process_results()`
3. Create widget in `MainWindow.build_ui()`
4. Wire up data binding in `apply_results()`

## License

Internal use only - Adidas Manufacturing

## Support

For issues or questions, contact the EDTE team or submit an issue in this repository.
