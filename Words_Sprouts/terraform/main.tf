provider "aws" {
  region = "ap-southeast-1"
}

# --------------------------
# DynamoDB Tables
# --------------------------
resource "aws_dynamodb_table" "words" {
  name         = "wordsprout_words"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "date"
  attribute {
    name = "date"
    type = "S"
  }
}

resource "aws_dynamodb_table" "progress" {
  name         = "wordsprout_progress"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "user_id"
  range_key    = "date"
  attribute {
    name = "user_id"
    type = "S"
  }
  attribute {
    name = "date"
    type = "S"
  }
}

resource "aws_dynamodb_table" "users" {
  name         = "wordsprout_users"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "username"
  attribute {
    name = "username"
    type = "S"
  }
}

# --------------------------
# Lambda IAM Role
# --------------------------
resource "aws_iam_role" "lambda_role" {
  name = "wordsprout_lambda_role"
  assume_role_policy = <<POLICY
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Action": "sts:AssumeRole",
      "Principal": { "Service": "lambda.amazonaws.com" },
      "Effect": "Allow"
    }
  ]
}
POLICY
}

resource "aws_iam_role_policy_attachment" "lambda_policy" {
  role       = aws_iam_role.lambda_role.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonDynamoDBFullAccess"
}

resource "aws_iam_role_policy_attachment" "lambda_bedrock_policy" {
  role       = aws_iam_role.lambda_role.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonBedrockFullAccess"
}

resource "aws_iam_role_policy_attachment" "lambda_logs_policy" {
  role       = aws_iam_role.lambda_role.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

# --------------------------
# Lambda Function
# --------------------------
resource "aws_lambda_function" "api_lambda" {
  function_name = "wordsprout_lambda"
  runtime       = "python3.11"
  handler       = "handler.lambda_handler"
  filename      = "../lambda/lambda.zip"
  role          = aws_iam_role.lambda_role.arn
  timeout       = 30
  memory_size   = 256
}

# Lambda permission for API Gateway
resource "aws_lambda_permission" "api_gateway" {
  statement_id  = "AllowExecutionFromAPIGateway"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.api_lambda.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.api.execution_arn}/*/*"
}

# Lambda permission for EventBridge
resource "aws_lambda_permission" "eventbridge" {
  statement_id  = "AllowExecutionFromEventBridge"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.api_lambda.function_name
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.daily_word_generation.arn
}

# --------------------------
# EventBridge (CloudWatch Events)
# --------------------------
resource "aws_cloudwatch_event_rule" "daily_word_generation" {
  name                = "wordsprout-daily-words"
  description         = "Trigger Lambda to generate daily words at 12:00 AM SGT"
  schedule_expression = "cron(1 16 * * ? *)"
}

resource "aws_cloudwatch_event_target" "lambda_target" {
  rule      = aws_cloudwatch_event_rule.daily_word_generation.name
  target_id = "WordSproutLambdaTarget"
  arn       = aws_lambda_function.api_lambda.arn
  
  input = jsonencode({
    "source"      = "aws.events"
    "detail-type" = "Scheduled Event"
    "detail"      = {
      "action" = "generate_daily_words"
    }
  })
}

# --------------------------
# API Gateway HTTP API
# --------------------------
resource "aws_apigatewayv2_api" "api" {
  name          = "wordsprout-api"
  protocol_type = "HTTP"
}

resource "aws_apigatewayv2_integration" "lambda_integration" {
  api_id           = aws_apigatewayv2_api.api.id
  integration_type = "AWS_PROXY"
  integration_uri  = aws_lambda_function.api_lambda.arn
}

resource "aws_apigatewayv2_route" "route" {
  api_id    = aws_apigatewayv2_api.api.id
  route_key = "ANY /{proxy+}"
  target    = "integrations/${aws_apigatewayv2_integration.lambda_integration.id}"
}

resource "aws_apigatewayv2_stage" "default" {
  api_id      = aws_apigatewayv2_api.api.id
  name        = "$default"
  auto_deploy = true
}

# --------------------------
# Frontend S3 Bucket
# --------------------------
resource "aws_s3_bucket" "frontend" {
  bucket = "wordsprout-ui"
}

resource "aws_s3_bucket_website_configuration" "frontend_website" {
  bucket = aws_s3_bucket.frontend.id
  
  index_document {
    suffix = "index.html"
  }
}

resource "aws_s3_bucket_policy" "frontend_policy" {
  bucket = aws_s3_bucket.frontend.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid       = "PublicReadGetObject"
        Effect    = "Allow"
        Principal = "*"
        Action    = "s3:GetObject"
        Resource  = "${aws_s3_bucket.frontend.arn}/*"
      }
    ]
  })
}

# --------------------------
# CloudFront Distribution
# --------------------------
resource "aws_cloudfront_distribution" "frontend_cf" {
  origin {
    domain_name = aws_s3_bucket.frontend.bucket_regional_domain_name
    origin_id   = "wordsprout-s3"
  }

  enabled             = true
  is_ipv6_enabled     = true
  default_root_object = "index.html"

  default_cache_behavior {
    allowed_methods  = ["GET", "HEAD", "OPTIONS"]
    cached_methods   = ["GET", "HEAD"]
    target_origin_id = "wordsprout-s3"
    viewer_protocol_policy = "redirect-to-https"

    forwarded_values {
      query_string = false
      cookies { forward = "none" }
    }
  }

  restrictions {
    geo_restriction {
      restriction_type = "none"
    }
  }

  viewer_certificate {
    acm_certificate_arn      = "arn:aws:acm:us-east-1:758374974726:certificate/1ce20485-8aed-41aa-bf75-28fa5dc4b1d7"
    ssl_support_method       = "sni-only"
    minimum_protocol_version = "TLSv1.2_2021"
  }

  aliases = ["wordsprout.satyajitlembhe.com"]
}

# --------------------------
# Route 53 Record
# --------------------------
resource "aws_route53_record" "cname" {
  zone_id = "Z06819324ZEHF2GS3FCQ"  # Replace with your own Hosted Zone ID
  name    = "wordsprout.satyajitlembhe.com"
  type    = "A"
  
  alias {
    name                   = aws_cloudfront_distribution.frontend_cf.domain_name
    zone_id                = aws_cloudfront_distribution.frontend_cf.hosted_zone_id
    evaluate_target_health = false
  }
}

# --------------------------
# Outputs
# --------------------------
output "api_url" {
  value = aws_apigatewayv2_api.api.api_endpoint
}

output "frontend_bucket" {
  value = aws_s3_bucket.frontend.bucket
}

output "cloudfront_url" {
  value = aws_cloudfront_distribution.frontend_cf.domain_name
}