import json
import boto3
from datetime import date, datetime, timezone, timedelta
import logging
import hashlib
from decimal import Decimal

# Configure logging
logger = logging.getLogger()
logger.setLevel(logging.INFO)

SGT = timezone(timedelta(hours=8))

def today_sgt():
    return datetime.now(SGT).strftime('%Y-%m-%d')

# Custom JSON encoder for DynamoDB Decimal types
class DecimalEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, Decimal):
            return int(obj) if obj % 1 == 0 else float(obj)
        return super(DecimalEncoder, self).default(obj)

# Bedrock and DynamoDB clients
bedrock = boto3.client("bedrock-runtime", region_name="ap-southeast-1")
dynamodb = boto3.resource("dynamodb")

words_table = dynamodb.Table("wordsprout_words")
progress_table = dynamodb.Table("wordsprout_progress")
users_table = dynamodb.Table("wordsprout_users")

def hash_password(password):
    """Hash password using SHA-256"""
    return hashlib.sha256(password.encode()).hexdigest()

def authenticate_user(username, password):
    """Authenticate user login"""
    try:
        response = users_table.get_item(Key={'username': username})
        
        if 'Item' not in response:
            return {"success": False, "message": "Invalid username or password"}
        
        user = response['Item']
        hashed_password = hash_password(password)
        
        if user['password'] == hashed_password:
            return {
                "success": True, 
                "user_id": user['user_id'],
                "username": user['username'],
                "name": user['name'],
                "total_words_learned": user.get('total_words_learned', 0)
            }
        else:
            return {"success": False, "message": "Invalid username or password"}
            
    except Exception as e:
        logger.error(f"Error authenticating user: {str(e)}")
        return {"success": False, "message": "Authentication error"}

def get_user_progress(user_id):
    """Get user's learning progress from DynamoDB"""
    try:
        response = progress_table.query(
            KeyConditionExpression="user_id = :user_id",
            ExpressionAttributeValues={
                ":user_id": user_id
            }
        )
        
        all_learned_words = []
        total_count = 0
        
        for item in response['Items']:
            learned_words = item.get('learned_words', [])
            all_learned_words.extend(learned_words)
            total_count += len(learned_words)
        
        return {
            "success": True, 
            "learned_words": all_learned_words,
            "total_words_learned": total_count
        }
    except Exception as e:
        logger.error(f"Error getting user progress: {str(e)}")
        return {"success": False, "learned_words": [], "total_words_learned": 0}

def save_user_progress(user_id, learned_words, total_count):
    """Save user's learning progress to DynamoDB - only today's words per date record"""
    try:
        today = today_sgt()
        
        # Filter to only today's words for this date record
        todays_words = [
            w for w in learned_words
            if w.get('learnedDate', '').startswith(today)
        ]
        
        progress_table.put_item(
            Item={
                "user_id": user_id,
                "date": today,
                "learned_words": todays_words,
                "total_words_learned": total_count,
                "last_updated": today_sgt()
            }
        )
        
        return {"success": True, "message": "Progress saved successfully"}
    except Exception as e:
        logger.error(f"Error saving user progress: {str(e)}")
        return {"success": False, "message": "Error saving progress"}

def handle_scheduled_word_generation():
    """Handle scheduled word generation from EventBridge"""
    try:
        today = today_sgt()
        logger.info(f"Scheduled word generation for date: {today}")
        
        # Check if words already exist for today
        try:
            response = words_table.get_item(Key={"date": today})
            if "Item" in response:
                logger.info(f"Words already exist for {today}, skipping generation")
                return {
                    "statusCode": 200,
                    "body": json.dumps({
                        "message": f"Words already exist for {today}",
                        "date": today,
                        "words_count": len(response["Item"]["words"])
                    }, cls=DecimalEncoder)
                }
        except Exception as e:
            logger.error(f"Error checking existing words: {str(e)}")
        
        # Generate new words
        logger.info(f"Generating new words for {today}")
        existing_words = get_all_existing_words()
        words = generate_words(exclude_words=existing_words)
        
        # Save to DynamoDB
        words_table.put_item(Item={
            "date": today, 
            "words": words,
            "generated_at": today,
            "source": "scheduled"
        })
        
        logger.info(f"Successfully generated and saved {len(words)} words for {today}")
        
        return {
            "statusCode": 200,
            "body": json.dumps({
                "message": f"Successfully generated words for {today}",
                "date": today,
                "words_count": len(words),
                "words": words
            }, cls=DecimalEncoder)
        }
        
    except Exception as e:
        logger.error(f"Error in scheduled word generation: {str(e)}")
        return {
            "statusCode": 500,
            "body": json.dumps({
                "error": "Failed to generate scheduled words",
                "message": str(e)
            }, cls=DecimalEncoder)
        }

def get_all_existing_words():
    """Fetch words from last 30 days to avoid recent duplicates"""
    try:
        existing = set()
        today = datetime.now(SGT)
        for i in range(30):
            d = (today - timedelta(days=i)).strftime('%Y-%m-%d')
            response = words_table.get_item(Key={"date": d})
            if "Item" in response:
                for w in response["Item"].get("words", []):
                    existing.add(w.get("word", "").upper())
        return existing
    except Exception as e:
        logger.error(f"Error fetching existing words: {str(e)}")
        return set()

def get_fallback_words():
    """Return fallback words for 8-year-olds"""
    return [
        {
            "word": "HAPPY",
            "meaning": "Feeling joy and pleasure",
            "example": "I am happy when I play with my friends."
        },
        {
            "word": "BRAVE",
            "meaning": "Having courage and not being afraid",
            "example": "The brave firefighter saved the cat from the tree."
        },
        {
            "word": "KIND",
            "meaning": "Being nice and helpful to others",
            "example": "She was kind to share her toys with me."
        },
        {
            "word": "SMART",
            "meaning": "Being clever and good at learning",
            "example": "You are smart because you solved that puzzle."
        },
        {
            "word": "FRIEND",
            "meaning": "Someone you like and enjoy spending time with",
            "example": "My best friend and I love to play together."
        }
    ]

def generate_words(exclude_words=None):
    exclude_words = exclude_words or set()
    exclude_list = ', '.join(sorted(exclude_words)) if exclude_words else 'None'
    try:
        prompt = f"""Generate exactly 5 NEW English vocabulary words suitable for an 8-year-old child.
Do NOT use any of these already used words: {exclude_list}

For each word, provide:
1. The word (in uppercase)
2. A simple meaning/definition
3. An example sentence using the word

Return the response as a JSON array with this exact format:
[
  {{"word": "HAPPY", "meaning": "Feeling joy and pleasure", "example": "I am happy when I play with my friends."}}
]"""
        
        response = bedrock.invoke_model(
            modelId="arn:aws:bedrock:ap-southeast-1:758374974726:application-inference-profile/ikqziecqf7i9",
            body=json.dumps({
                "anthropic_version": "bedrock-2023-05-31",
                "max_tokens": 1000,
                "messages": [
                    {
                        "role": "user",
                        "content": prompt
                    }
                ]
            })
        )
        
        result = json.loads(response['body'].read())
        content = result['content'][0]['text']
        
        # Extract JSON from the response
        start_idx = content.find('[')
        end_idx = content.rfind(']') + 1
        
        if start_idx != -1 and end_idx != -1:
            words_json = content[start_idx:end_idx]
            words = json.loads(words_json)
            # Check if any returned words are duplicates
            duplicates = [w for w in words if w.get('word', '').upper() in exclude_words]
            if duplicates:
                logger.warning(f"Bedrock returned {len(duplicates)} duplicate(s): {[d['word'] for d in duplicates]}. Retrying with expanded exclude list.")
                new_exclude = exclude_words | {w.get('word', '').upper() for w in words}
                return generate_words(exclude_words=new_exclude)
            logger.info(f"Generated {len(words)} words successfully from Bedrock")
            return words
        else:
            logger.warning("Could not parse JSON from Bedrock response, using fallback")
            return get_fallback_words()
            
    except Exception as e:
        logger.error(f"Error generating words from Bedrock: {str(e)}")
        logger.info("Using fallback words")
        return get_fallback_words()

def lambda_handler(event, context):
    try:
        logger.info(f"Received event: {json.dumps(event)}")
        
        # Check if this is a scheduled event from EventBridge
        if event.get('source') == 'aws.events' and event.get('detail-type') == 'Scheduled Event':
            logger.info("Processing scheduled word generation event")
            return handle_scheduled_word_generation()
        
        # Parse the request for API calls
        http_method = event.get('httpMethod', event.get('requestContext', {}).get('http', {}).get('method', 'GET'))
        path = event.get('path', event.get('rawPath', '/'))
        body = event.get('body')
        
        logger.info(f"Parsed - Method: {http_method}, Path: {path}")
        
        if body:
            try:
                body = json.loads(body)
            except:
                body = {}
        else:
            body = {}
        
        headers = {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
            "Access-Control-Allow-Headers": "Content-Type, Authorization"
        }
        
        # Handle OPTIONS request for CORS
        if http_method == 'OPTIONS':
            return {
                "statusCode": 200,
                "headers": headers,
                "body": json.dumps({"message": "OK"})
            }
        
        # Route: Login
        if path == '/login' and http_method == 'POST':
            username = body.get('username')
            password = body.get('password')
            
            if not username or not password:
                return {
                    "statusCode": 400,
                    "headers": headers,
                    "body": json.dumps({"success": False, "message": "Username and password required"})
                }
            
            result = authenticate_user(username, password)
            return {
                "statusCode": 200 if result['success'] else 401,
                "headers": headers,
                "body": json.dumps(result, cls=DecimalEncoder)
            }
        
        # Route: Get user progress
        elif path == '/progress' and http_method == 'GET':
            user_id = event.get('queryStringParameters', {}).get('user_id') if event.get('queryStringParameters') else None
            
            if not user_id:
                return {
                    "statusCode": 400,
                    "headers": headers,
                    "body": json.dumps({"success": False, "message": "User ID required"})
                }
            
            result = get_user_progress(user_id)
            return {
                "statusCode": 200,
                "headers": headers,
                "body": json.dumps(result, cls=DecimalEncoder)
            }
        
        # Route: Save user progress
        elif path == '/progress' and http_method == 'POST':
            user_id = body.get('user_id')
            learned_words = body.get('learned_words', [])
            total_count = body.get('total_count', 0)
            
            if not user_id:
                return {
                    "statusCode": 400,
                    "headers": headers,
                    "body": json.dumps({"success": False, "message": "User ID required"})
                }
            
            result = save_user_progress(user_id, learned_words, total_count)
            return {
                "statusCode": 200,
                "headers": headers,
                "body": json.dumps(result, cls=DecimalEncoder)
            }
        
        # Default: Get today's words
        else:
            today = today_sgt()
            logger.info(f"Checking words for date: {today}")

            # Check if words already generated for today
            try:
                response = words_table.get_item(Key={"date": today})
                if "Item" in response:
                    words = response["Item"]["words"]
                    logger.info(f"Found existing words for {today}")
                else:
                    logger.info(f"Generating new words for {today}")
                    existing_words = get_all_existing_words()
                    words = generate_words(exclude_words=existing_words)
                    words_table.put_item(Item={"date": today, "words": words})
                    logger.info(f"Saved new words to DynamoDB")
            except Exception as e:
                logger.error(f"DynamoDB error: {str(e)}")
                words = generate_words(exclude_words=get_all_existing_words())

            return {
                "statusCode": 200,
                "body": json.dumps(words, cls=DecimalEncoder),
                "headers": headers
            }
        
    except Exception as e:
        logger.error(f"Lambda handler error: {str(e)}")
        return {
            "statusCode": 200,
            "body": json.dumps(get_fallback_words(), cls=DecimalEncoder),
            "headers": headers
        }