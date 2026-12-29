# CloudWatch integration

This project uses the CloudWatch Agent on the K3s EC2 host. Install the agent on the host (not in the app container), attach an EC2 instance role with `CloudWatchAgentServerPolicy`, and apply the configuration in `agent-config.json`. Example for Amazon Linux 2023: install `amazon-cloudwatch-agent`, copy this file to `/opt/aws/amazon-cloudwatch-agent/etc/amazon-cloudwatch-agent.json`, then run `amazon-cloudwatch-agent-ctl -a fetch-config -m ec2 -c file:/opt/aws/amazon-cloudwatch-agent/etc/amazon-cloudwatch-agent.json -s`. On Ubuntu, use the matching AWS package for the architecture.

The role should be attached to the EC2 instance profile. Do not put access keys in the manifest or repository. CloudWatch Agent config paths/log files may differ by OS; confirm `/var/log/syslog` exists.
