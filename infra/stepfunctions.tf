locals {
  state_machine_definition = jsonencode({
    Comment = "Fairweather claims checker PoC"
    StartAt = "InvokeAgent"
    States = {
      InvokeAgent = {
        Type       = "Task"
        Resource   = aws_lambda_function.agent.arn
        ResultPath = "$.agent"
        Retry = [
          {
            ErrorEquals     = ["Lambda.ServiceException", "Lambda.AWSLambdaException", "Lambda.SdkClientException", "Lambda.TooManyRequestsException", "States.TaskFailed"]
            IntervalSeconds = 2
            MaxAttempts     = 2
            BackoffRate     = 2.0
          }
        ]
        Catch = [
          {
            ErrorEquals = ["States.ALL"]
            ResultPath  = "$.error"
            Next        = "ErrorReferral"
          }
        ]
        Next = "PolicyChecks"
      }

      PolicyChecks = {
        Type       = "Task"
        Resource   = aws_lambda_function.task["policy-checks"].arn
        ResultPath = "$.eligibility"
        Catch = [
          {
            ErrorEquals = ["States.ALL"]
            ResultPath  = "$.error"
            Next        = "ErrorReferral"
          }
        ]
        Next = "EligibilityChoice"
      }

      EligibilityChoice = {
        Type = "Choice"
        Choices = [
          {
            Variable     = "$.eligibility.outcome"
            StringEquals = "pass"
            Next         = "FetchWeather"
          }
        ]
        Default = "RecordEarlyDecision"
      }

      RecordEarlyDecision = {
        Type       = "Pass"
        InputPath  = "$.eligibility"
        ResultPath = "$.decision"
        Next       = "RecordDecision"
      }

      FetchWeather = {
        Type       = "Task"
        Resource   = aws_lambda_function.task["weather-fetch"].arn
        ResultPath = "$.weather"
        Retry = [
          {
            ErrorEquals     = ["Lambda.ServiceException", "Lambda.AWSLambdaException", "Lambda.SdkClientException", "Lambda.TooManyRequestsException", "States.TaskFailed"]
            IntervalSeconds = 2
            MaxAttempts     = 2
            BackoffRate     = 2.0
          }
        ]
        Catch = [
          {
            ErrorEquals = ["States.ALL"]
            ResultPath  = "$.error"
            Next        = "ErrorReferral"
          }
        ]
        Next = "WeatherChoice"
      }

      WeatherChoice = {
        Type = "Choice"
        Choices = [
          {
            Variable     = "$.weather.outcome"
            StringEquals = "pass"
            Next         = "CompareTrigger"
          }
        ]
        Default = "RecordWeatherReferral"
      }

      RecordWeatherReferral = {
        Type       = "Pass"
        InputPath  = "$.weather"
        ResultPath = "$.decision"
        Next       = "RecordDecision"
      }

      CompareTrigger = {
        Type       = "Task"
        Resource   = aws_lambda_function.task["compare-trigger"].arn
        ResultPath = "$.trigger"
        Catch = [
          {
            ErrorEquals = ["States.ALL"]
            ResultPath  = "$.error"
            Next        = "ErrorReferral"
          }
        ]
        Next = "TriggerChoice"
      }

      TriggerChoice = {
        Type = "Choice"
        Choices = [
          {
            Variable     = "$.trigger.outcome"
            StringEquals = "pay"
            Next         = "PayBranch"
          },
          {
            Variable     = "$.trigger.outcome"
            StringEquals = "reject"
            Next         = "RejectBranch"
          }
        ]
        Default = "ErrorReferral"
      }

      PayBranch = {
        Type       = "Pass"
        InputPath  = "$.trigger"
        ResultPath = "$.decision"
        Next       = "RecordDecision"
      }

      RejectBranch = {
        Type       = "Pass"
        InputPath  = "$.trigger"
        ResultPath = "$.decision"
        Next       = "RecordDecision"
      }

      ErrorReferral = {
        Type = "Pass"
        Result = {
          outcome           = "refer_to_analyst"
          primaryReasonCode = "processing_error"
          reasonCodes       = ["processing_error"]
        }
        ResultPath = "$.decision"
        Next       = "RecordDecision"
      }

      RecordDecision = {
        Type       = "Task"
        Resource   = aws_lambda_function.task["record-decision"].arn
        ResultPath = "$.recorded"
        Catch = [
          {
            ErrorEquals = ["States.ALL"]
            ResultPath  = "$.error"
            Next        = "DecisionWriteFailed"
          }
        ]
        End = true
      }

      DecisionWriteFailed = {
        Type  = "Fail"
        Error = "DecisionWriteFailed"
        Cause = "The decision writer failed. The claim stays for manual analyst handling."
      }
    }
  })
}

resource "aws_sfn_state_machine" "claims" {
  name       = "${local.name}-claims"
  role_arn   = aws_iam_role.sfn.arn
  type       = "STANDARD"
  definition = local.state_machine_definition
  tags       = local.common_tags
}
