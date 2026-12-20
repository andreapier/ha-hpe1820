# Home Assistant HPE1820 Integration

[![Linting](https://github.com/andreapier/ha-hpe1820/actions/workflows/linting.yaml/badge.svg)](https://github.com/andreapier/ha-hpe1820/actions/workflows/linting.yaml)
[![Testing](https://github.com/andreapier/ha-hpe1820/actions/workflows/testing.yaml/badge.svg)](https://github.com/andreapier/ha-hpe1820/actions/workflows/testing.yaml)
[![Coverage Status](https://coveralls.io/repos/github/andreapier/ha-hpe1820/badge.svg?branch=main)](https://coveralls.io/github/andreapier/ha-hpe1820?branch=main)
[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://github.com/andreapier/ha-hpe1820)



This project is a [Home Assistant](https://www.home-assistant.io/) integration for your HPE1820 switch.

## Supported Systems

This integration supports HPE1820. The following systems are known to work:
- [J9983A](https://support.hpe.com/hpesc/public/docDisplay?docId=c04625984&page=GUID-1105B59F-E442-4FBA-A857-12BF25586E53.html&docLocale=en_US)

**Available functionalities**
- Configuration flow implemented to add login credentials
- Turn PoE ports on and off while preserving their configuration
- Optional PoE monitoring and per-port settings

## Installation

### Download the Integration
1. Create a new folder in your configuration folder (where the `configuration.yaml` lives) called `custom_components`
2. Download the [latest version](https://github.com/andreapier/ha-hpe1820/releases) into the `custom_components`
   folder so that the full path from your config folder is `custom_components/hpe1820/`
3. Restart Home Assistant. If it's your only custom component you'll see a warning in your logs.
4. Once Home Assistant is started, from the UI go to Configuration > Integrations > Add Integrations. Search for
   "HPE1820". After selecting, dependencies will be downloaded and it could take up to a minute.

### Setup

<img src="https://github.com/andreapier/ha-hpe1820/blob/main/images/setup.png" width="400">

- Ip: is the LAN IP of the switch.
- Username: is your username to access the admin page via web.
- Password: is your password to access the admin page via web.

### Options

In the option page you can configure the polling timeout. To proceed with the configuration,
open the integration page and click on HPE1820 integration. Once the page is opened, you should see the following integration page:

<img src="https://github.com/andreapier/ha-hpe1820/blob/main/images/configure.png" width="400"/>

To configure the integration, click on "Configure".

<img src="https://github.com/andreapier/ha-hpe1820/blob/main/images/options.png" width="400"/>

## Troubleshooting

If you encounter an issue, providing `DEBUG` logs can greatly assist in identifying the bug. Please follow these steps to send the debug logs:

1. Navigate to the integration configuration page in Home Assistant: **Settings > Devices & Services > HPE1820**.
2. Enable debug logging by clicking on **Enable debug logging**.
3. Reload the integration by selecting **Reload** from the three-dot menu.
4. Reproduce the error (e.g., power on/off a port, configure the integration, etc.).
5. After reproducing the error, return to the Integration configuration page and click **Disable debug logging**.
6. Your browser will prompt you to download the log file.
7. Ensure that the logs do not contain sensitive information, as we do not log credentials or access tokens.
8. Send the logs via a secure method. **Do not post your logs on public platforms**.

<img src="https://github.com/andreapier/ha-hpe1820/blob/main/images/debug.png">

## Contributing

We are very open to the community's contributions - be it a quick fix of a typo, or a completely new feature!
You don't need to be a Python expert to provide meaningful improvements. To learn how to get started, check
out our [Contributor Guidelines](https://github.com/andreapier/ha-hpe1820/blob/main/CONTRIBUTING.md) first,
and ask for help in our [Discord channel](https://discord.gg/NSmAPWw8tE) if you have questions.

## Development

We welcome external contributions, even though the project was initially intended for personal use. If you think some
parts could be exposed with a more generic interface, please open a [GitHub issue](https://github.com/andreapier/ha-hpe1820/issues)
to discuss your suggestion.

### Dev Environment

To create a virtual environment and install the project and its dependencies, execute the following commands in your
terminal:

```bash
# Initialize the environment with the latest version of Home Assistant
E_HASS_VERSION=$(curl --silent "https://api.github.com/repos/home-assistant/core/releases/latest" | grep -Po "(?<=\"tag_name\": \").*(?=\")")
./scripts/init $E_HASS_VERSION
source venv/bin/activate

# Install pre-commit hooks
pre-commit install
```

Instead, if you want to develop and test this integration with a different Home Assistant version, just pass the
version to the init script:
```bash
# Initialize the environment Home Assistant 2024.1.1
./scripts/init 2024.1.1
source venv/bin/activate

# Install pre-commit hooks
pre-commit install
```

### Testing Changes in Home Assistant

To test your changes in an actual Home Assistant environment, you may use the Docker container available in our
`compose.yaml` file. Launch the container with the following command:

```bash
docker compose up -d
```

Then, navigate to `http://localhost:8123` in your web browser to set up your Home Assistant instance. Follow the standard
procedure to install the integration, as you would in a typical installation.

The container is configured to automatically mount the `custom_components/` and `config/` directories from your local
workspace. To see changes reflected in Home Assistant, make sure to restart the instance through the UI each time
you update the integration.

### Coding Guidelines

To maintain a consistent codebase, we utilize [flake8][1] and [black][2]. Consistency is crucial as it
helps readability, reduces errors, and facilitates collaboration among developers.

To ensure that every commit adheres to our coding standards, we've integrated [pre-commit hooks][3].
These hooks automatically run `flake8` and `black` before each commit, ensuring that all code changes
are automatically checked and formatted.

For details on how to set up your development environment to make use of these hooks, please refer to the
[Development][4] section of our documentation.

[1]: https://pypi.org/project/flake8/
[2]: https://github.com/ambv/black
[3]: https://pre-commit.com/
[4]: https://github.com/andreapier/ha-hpe1820#development

### Testing

Ensuring the robustness and reliability of our code is paramount. Therefore, all contributions must include
at least one test to verify the intended behavior.

To run against the same Home Assistant release as CI, download the latest stable test fixtures
and use the Python version printed by the second command.

```bash
./scripts/download_fixtures.sh "$(curl -fsSL https://api.github.com/repos/home-assistant/core/releases/latest | jq -er .tag_name)"
cat tests/hass/python-version
```

With that Python active, run the integration suite through tox.

```bash
python -m pip install tox
python -m tox -e py
```

### Port status

Each PoE port has a delivery sensor and a fault sensor. Their attributes show the
switch status and fault reason. A separate fault reason sensor is optional. They use the normal PoE summary. Port descriptions
are read once at startup and appear beside the port number. Existing entity IDs
and names customized in Home Assistant are preserved.

### Optional power monitoring

Enable individual sensors on the switch's device page. Optional periodic sampling is off by default.
The dashboard supplies the switch name, description and firmware at startup. Optional sensors
cover uptime, PoE status, management mode, budget, consumption, remaining watts and utilization.
Each PoE port offers output power, voltage, current, temperature, class and maximum power.
When the firmware reports a class instead of a numeric maximum, maximum watts stay unavailable.

Start with output power on one port. Sensors sharing a page share one request. The integration
rotates through enabled pages during normal refreshes, reading at most one optional page per refresh.
Choose a monitoring profile in the options. Conservative (default) spaces readings
about 120 seconds apart, Balanced 60 seconds and Responsive 30 seconds. The main
poll interval also applies. Faster profiles increase switch load and have only
been tested with simulated responses. At the default interval, enabling all 12 ports and the budget gives
a sample about every 26 minutes per page when all ports deliver power. Disabled ports are skipped.
Idle ports are sampled less often. Port changes take priority within the same request budget.
The first reading arrives on a subsequent refresh.
Optional requests time out after four seconds. Network or switch errors pause extra requests for
15 minutes. Malformed pages pause only that page, and unavailable fields do not suppress valid readings. These limits reduce load but cannot guarantee how the switch will respond.

Enable PoE energy for the switch or individual ports to estimate kWh without a helper.
Energy and power share a request. Energy uses trapezoidal integration between valid
samples and restores the accumulated total after restart. Missing readings, expired
samples and restarts break the calculation. Sparse readings may miss short changes.
Choose the total or individual ports in the Energy dashboard to avoid double counting.
PoE output excludes the switch's own consumption.

### PoE configuration

Existing switches retain their entity IDs. Each change reads the selected port's edit
form, skips writes when the requested settings already match, preserves unrelated settings and checks the result against a fresh form. If the
switch hides the PoE+ control at capacity, a fresh port summary must confirm standard PoE mode. Otherwise
the integration refuses the write. A failed verification can mean a partial change.
Check the port in the switch UI before retrying.

Optional configuration entities are disabled by default. Priority and detection use
the labels shown by the switch. The schedule selector uses existing schedules and
shares the optional request budget above. Setting a power limit in watts switches
that port to User mode. Choose Class in the PoE limit mode selector to restore class-based limits. Lower a custom
limit above 15.4 W before switching off PoE+.

### Switch login sessions

Home Assistant shares one login per configured switch across polls and port changes.
This can occupy one web session slot while the integration is running. There are no
background keep-alive requests. If the switch expires the session, a read that receives
a login challenge can sign in once and retry. A configuration submission is never
automatically repeated. If verification fails, check the port before trying again.

Unloading the integration or stopping Home Assistant normally releases the session.
If the switch is unreachable or Home Assistant stops abruptly, the switch may retain
the session until its own timeout. A full session table (HTTP 503) causes the current
operation to fail without an immediate login retry.

### Connection diagnostics

Five optional diagnostic sensors use existing traffic. They report the last successful
operation, last valid power reading, port summary response time, consecutive failed
operations and successful session renewals. Counters reset when the integration reloads.
A failed optional measurement does not count as a failed port refresh. The power timestamp
stays unknown until an enabled monitoring page returns a valid wattage.

### Switch identity

Each switch can be configured once, even if it is reachable at several addresses.
Existing entries adopt their serial number on the first successful refresh. If two
entries refer to the same switch, only one loads. Check your automations before
removing a duplicate entry. A different serial at a saved address blocks setup to
avoid controlling a replacement switch unintentionally.

### Change PoE on several ports

Use the **Set PoE on ports** action to change several ports on one switch.

```yaml
action: hpe1820.set_poe
data:
  ports: [3, 4, 9]
  enabled: false
```

If several switches are loaded, select a switch in the action editor or include
its Home Assistant `config_entry_id` in `data`. The action checks the entire list
before making changes, ignores duplicate numbers and processes ports in order
in one session. Each port keeps its own priority, schedule and power settings.
If any change cannot be verified, the action stops and reports the confirmed
ports. Earlier changes stay in effect. Check the failed port before retrying.

After a change, delivery and fault readings are unknown until a fresh port
summary confirms them. The administrative switch shows the verified setting.

English and Italian labels are localized by Home Assistant. For automations using
raw select values, use `high`, `low`, `none` for priority, `class`, `user` for limits,
and `dot3af_at`, `dot3af_at_legacy` for detection. Schedule names remain unchanged.
