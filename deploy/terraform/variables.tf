variable "aws_region" {
  description = "AWS region where the Mini Cloud host will be deployed"
  type        = string
  default     = "us-east-1"
}

variable "instance_type" {
  description = "EC2 instance type for running the Mini Cloud Docker stack"
  type        = string
  default     = "t3.medium"
}

variable "repo_url" {
  description = "Git repository URL containing the Mini Cloud codebase"
  type        = string
  default     = "https://github.com/example/mini-cloud.git"
}

variable "repo_branch" {
  description = "Git branch to deploy"
  type        = string
  default     = "main"
}

variable "jwt_secret_key" {
  description = "JWT signing secret injected into .env on the EC2 host"
  type        = string
  sensitive   = true
}

variable "allowed_ssh_cidr" {
  description = "CIDR block allowed to SSH into the Mini Cloud EC2 instance"
  type        = string
  default     = "0.0.0.0/0"
}

variable "key_name" {
  description = "Optional EC2 key pair name for SSH access"
  type        = string
  default     = null
}
