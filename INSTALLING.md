## Installing pyEFIS and FIX-Gateway

> **These snap instructions are out of date for this fork.** The `fixgateway`
> and `pyefis` snaps are behind this repository and lack Synthetic Vision,
> navigation-data currency and the other features added here. To run the
> current code, install from source instead:
>
> - [docs/running_from_source.md](docs/running_from_source.md) - clone, venv,
>   `[qt,svs]` extras, and running pyEfis against FIX-Gateway.
> - [docs/wiki/Headless-Linux-Appliance.md](docs/wiki/Headless-Linux-Appliance.md) -
>   turning a box with no desktop into a boot-to-EFIS appliance.
>
> The reference flight unit is a Raspberry Pi 5 running Raspberry Pi OS
> (Debian 13 "trixie"), 64-bit, Python 3.13.

> **Installation requirement: crew alerts in your primary field of view.** If
> your panel runs crew alerting or warning and caution annunciator lamps, they
> are visual only. On every screen you fly from, a CAS marker or window, and
> every warning or caution lamp, must sit in your primary field of view. Where
> you mount each display is part of meeting it. pyEFIS does not check it. The
> requirement and how to check it from the seat:
> [docs/wiki/Designing-Your-Panel.md](docs/wiki/Designing-Your-Panel.md#installation-requirement-crew-alerts-in-your-primary-field-of-view).

The snap instructions below were written for 64-bit Raspbian bullseye and may not work on other versions or operating systems.

### Install the latest updates
Open a terminal window and run:
```
sudo apt update
sudo apt dist-upgrade -y
```

### Install snapd
Install snapd
```
sudo apt install -y snapd
```

Enable hotplug option in snapd:
```
sudo snap set system experimental.hotplug=true
```

Enable user-daemon mode:
```
sudo snap set system experimental.user-daemons=true
```

### Reboot
You must reboot before proceeding
```
sudo reboot
```

### Install snap core
Install core snap to update snapd
```
sudo snap install core
```

### Install FIX-Gateway
Install the fixgateway snap
```
sudo snap install fixgateway
```

### Install pyEFIS
Install the pyefis snap
```
sudo snap install pyefis
```

### Requirements for some hardware
Depending on what hardware you will be interfacing you may need to perform the steps in this section. It will not hurt to do them even if you don't use this hardware so you might just want to do them anyway and have your system prepared for future changes.
<br>
Snaps run in an isolated container and do not have un-restricted access to your system. Depending on what hardware you are using you might need to grant the fixgateway snap permissions to access the hardware.
<br>

#### CAN bus
If you are using CAN, allow fixgateway access to CAN:
```
sudo snap connect fixgateway:can-bus snapd
```

#### Serial ports
If you are using serial ports to access your hardware, allow fixgateway to access serial ports.

Add yourself to the dialout group:
```
sudo usermod -a -G dialout ${USER}
newgrp dialout
```

These next few steps are specific to your system so you will need to run commands to get some data and then use that data in other commands.

List serial port slots/plugs:
```
snap interface serial-port --attrs
```

In the output you are looking for the name of your serial port.
Now run command using that name replacing serial-name-here:
```
sudo snap connect fixgateway:serial-port snapd:serial-name-here
```

### Managing auto start
By default fixgateway and pyefis will auto start on reboot.<br>
To disable this edit the config files and change `AUTOSTART` to `false`
```
enabled:
  AUTO_START: true
```

pyefis config:
```
~/makerplane/pyefis/config/preferences.yaml.custom
```

fixgateway config:
```
~/makerplane/fixgw/config/preferences.yaml.custom
```

Below are commands to start/stop pyefis and fixgateway
#### Stop pyefis
```
sudo snap stop pyefis.daemon
```

#### Start pyefis:
```
sudo snap start pyefis.daemon
```

#### Stop fixgateway.daemon
```
sudo snap stop fixgateway.daemon
```

#### Start fixgateway.daemon:
```
sudo snap start fixgateway.daemon
```

### Cap the system journal
A warning logged over and over can fill the root filesystem. pyEFIS and FIX-Gateway each
pass at most 10 repeats of one log line a second and replace the rest with a
`suppressed N repeats` line (`log rate limit:` in each `default.yaml`; `per interval: 0`
turns it off). Cap the journal as well, for everything else on the box:
```
sudo mkdir -p /etc/systemd/journald.conf.d
sudo cp extras/extras/journald-aerocommons.conf /etc/systemd/journald.conf.d/50-aerocommons.conf
sudo systemctl restart systemd-journald
journalctl --disk-usage
```
The file sets `SystemMaxUse=200M` (on disk) and `RuntimeMaxUse=50M` (in RAM). Without it,
journald may take 10% of the root filesystem, up to 4 GB. It is the same file in the
pyEfis and FIX-Gateway repositories.

### Customizing or using different configuration file
Currently it is not possible to change the configuration filename with the auto start feature.<br>
You can edit the default, your changes will not be overwritten when the system is updated.<br>
In my case I have a `preferences.yaml.custom.left` and `preferences.yaml.custom.right` file for the left and right screens. I simply created a `preferences.yaml.custom` symlink to the correct file on each side.

On the left side I did:
```
cd ~/makerplane/pyefis/config
rm preferences.yaml.custom
ln -s preferences.yaml.custom.left preferences.yaml.custom
```

Now when it auto starts it uses the `preferences.yaml.custom.left` config

If you are starting new or only have a single display just edit the `preferences.yaml.custom` file to make customizations.
<br>
For more information on how to customize the display see [Screen Builder Documentation](https://github.com/makerplane/pyEfis/blob/master/docs/screenbuilder.md)


### Data for Synthetic Vision
The legacy Virtual VFR overlay, which read FAA CIFP data, has been removed. Synthetic Vision replaces it and uses the NASR airports pack from the makerplane-data updater, so the attitude display needs no CIFP download. See README.rst, "Virtual VFR (removed)".

### Important information:
NOTE: Upon starting a folder named makerplane will be created in your home folder and default configs copied into that folder.<br>
It will not overwrite any file that currently exists so your customizations are safe. If you would like to get updated default configs you could delete the old configs and then start pyefis and fixgateway.<br>

Directories you need to know:

  * pyefis configs: ~/makerplane/pyefis/config
  * fixgateway configs: ~/makerplane/fixgw/config
  * flight data recorder logs: ~/makerplane/pyefis/fdr

Commands:

  * stop fixgateway: `sudo snap stop fixgateway.daemon` 
  * start fixgateway: `sudo snap start fixgateway.daemon`
  * stop pyefis: `sudo snap stop pyefis.daemon`
  * start pyefis: `sudo snap start pyefis.daemon`
  * While stopped you can run them manually to see real time debug output:
  * pyefis: `pyefis.server --config-file=$HOME/makerplane/pyefis/config/default.yaml --debug`
  * fixgateway: `fixgateway.server --config-file=$HOME/makerplane/fixgw/config/default.yaml --debug`
  * fixgateway client: `fixgateway.client`
  * running fixgateway in FDR playback mode: `sudo snap start fixgateway.daemon; fixgateway.server --playback-start-time 2024-07-13-18:51:10`

Installing pyefis, FAA CIFP data, and fixgateway updates:
```
snap refresh
```

### Setup Android
If you want to use the Android feature you can find directions to setup Android [Here](ANDROID.md)


