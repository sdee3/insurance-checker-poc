variable "aws_region" {
  description = "AWS Region. The emulator uses us-east-1."
  type        = string
  default     = "us-east-1"
}

variable "project_name" {
  description = "Name prefix for PoC resources."
  type        = string
  default     = "fairweather-claims-poc"
}

variable "emulator_mode" {
  description = "Set true for local AWS Emulator runs."
  type        = bool
  default     = false
}

variable "emulator_endpoint" {
  description = "AWS Emulator HTTPS endpoint. Set when emulator_mode is true."
  type        = string
  default     = null
}

variable "emulator_ca_bundle" {
  description = "CA bundle for AWS Emulator. Defaults to ~/.aws/emulator/9297/ca.pem in emulator mode."
  type        = string
  default     = null
}

variable "ses_domain" {
  description = "Domain that receives claim email through the SES receipt rule."
  type        = string
  default     = "claims.fairweather.example"
}

variable "llm_provider" {
  description = "LLM adapter provider: bedrock on AWS, openrouter for PoC and local calls, stub for tests."
  type        = string
  default     = "bedrock"

  validation {
    condition     = contains(["bedrock", "openrouter", "stub"], var.llm_provider)
    error_message = "llm_provider must be bedrock, openrouter, or stub."
  }
}

variable "llm_base_url" {
  description = "Base URL for the OpenRouter API when llm_provider is openrouter."
  type        = string
  default     = "https://openrouter.ai/api/v1"
}

variable "llm_model_id" {
  description = "Model ID for the selected LLM provider."
  type        = string
  default     = "amazon.nova-lite-v1:0"
}

variable "llm_api_key_secret_arn" {
  description = "Secrets Manager ARN for the OpenRouter API key. Empty for Bedrock and stub."
  type        = string
  default     = ""
}

variable "agent_runtime_arn" {
  description = "Existing AgentCore Runtime ARN. Empty for local adapter runs."
  type        = string
  default     = ""
}

variable "prompt_version" {
  description = "Version label for the extraction prompt."
  type        = string
  default     = "extract-v1"
}

variable "weather_provider" {
  description = "Weather adapter: fixture for synthetic fixture data, openweather for the OpenWeather History API, mock for the local OpenWeather mock, http for a generic HTTP adapter."
  type        = string
  default     = "fixture"

  validation {
    condition     = contains(["fixture", "openweather", "mock", "http"], var.weather_provider)
    error_message = "weather_provider must be fixture, openweather, mock, or http."
  }
}

variable "weather_api_base_url" {
  description = "Base URL for the weather API when weather_provider is openweather, mock, or http. Empty uses the adapter default."
  type        = string
  default     = "https://history.openweathermap.org"
}

variable "weather_api_key_secret_arn" {
  description = "Secrets Manager ARN for the weather API key. Required for OpenWeather."
  type        = string
  default     = ""
}

variable "lambda_runtime" {
  description = "Runtime for the Lambda handlers."
  type        = string
  default     = "python3.13"
}

variable "log_retention_days" {
  description = "CloudWatch log retention for Lambda logs."
  type        = number
  default     = 14
}
