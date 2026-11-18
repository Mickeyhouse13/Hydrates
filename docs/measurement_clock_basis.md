# Clock basis and acquisition provenance (2026-11-18)

The MH-100 bus uses monotonic host elapsed time in seconds (TelemetryFrame.t_s) and records the host UNIX wall-clock instant in TelemetryFrame.sampled_wall_unix_s. The monitoring system has NO direct link to hardware trigger clocks.

File-based Raman export now uses t_s = host polling time relative to the bus start. It preserves source_file_mtime_unix_s separately and states timestamp_source=host_poll_relative_and_file_mtime_not_hardware_trigger. File modification time is a software-event timestamp, NOT the Raman laser acquisition time or exposure center. Re-polling an unchanged file does not refresh the adapter's last_update_s. A missing, empty or old spectrum is not claimed as fresh live acquisition.

The optional LabVIEW CSV bridge uses its own timestamp field only for validity checking; telemetry samples are timestamped at the host read, not at NI ADC conversion. The optional camera-file adapter likewise captures host observation time and file modification time separately. Scientific Raman/video/pressure/temperature synchronization and clock drift remain OPEN until real acquisition sources, triggers, latency and clock offsets are measured on the installation. Correlation between host timestamps alone MUST NOT be described as instrument-synchronized.
