output "instance_id" {
  description = "EC2 instance ID hosting Mini Cloud"
  value       = aws_instance.minicloud_host.id
}

output "public_ip" {
  description = "Public IPv4 address of the Mini Cloud host"
  value       = aws_instance.minicloud_host.public_ip
}

output "dashboard_url" {
  description = "Mini Cloud dashboard URL"
  value       = "http://${aws_instance.minicloud_host.public_ip}/"
}

output "grafana_url" {
  description = "Grafana monitoring URL"
  value       = "http://${aws_instance.minicloud_host.public_ip}:3000/"
}
