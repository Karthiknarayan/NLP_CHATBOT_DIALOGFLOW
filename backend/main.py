import re
from pathlib import Path

# Author: Dhaval Patel. Codebasics YouTube Channel
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
import backend.db_helper as db_helper
import backend.generic_helper as generic_helper
from backend.billGen import generate_bill_pdf
from configs.settings import MainSettings

app = FastAPI()
settings = MainSettings()

inprogress_orders = {}


def _parameter_values(parameters: dict, name: str):
    value = parameters.get(name)
    if value is None or value == "":
        return []
    return value if isinstance(value, list) else [value]


@app.post("/")
async def handle_post_request(request: Request):
#     return {"message": "hello"}

# @app.get("/")
# async def handle_get_request():
#     return {"message": "This endpoint only accepts POST requests. Please send a POST request."}

    # Retrieve the JSON data from the request
    payload = await request.json()

    # Extract the necessary information from the payload
    # based on the structure of the WebhookRequest from Dialogflow
    intent = payload['queryResult']['intent']['displayName']
    parameters = payload['queryResult']['parameters']
    output_contexts = payload['queryResult']['outputContexts']
    if output_contexts:
        session_id = generic_helper.extract_session_id(
            output_contexts[0]["name"]
        )
    else:
        session_id = None
    if intent == 'order complete - context:ongoing order':
        return complete_order(parameters, session_id, request)

    intent_handler_dict = {
        'New.order': add_to_order,
        'order.add -context:ongoing-order': add_to_order,
        'order.remove -context:ongoing-order': remove_from_order,
        'track.order context:ongoing-order': track_order
    }

    return intent_handler_dict[intent](parameters, session_id)


@app.get("/bills/{file_name}")
async def get_bill(file_name: str):
    if not re.fullmatch(r"order_\d+_bill\.pdf", file_name):
        return JSONResponse(
            status_code=404,
            content={"detail": "Bill not found"},
        )

    bill_directory = Path(settings.bill_storage_path).resolve()
    bill_path = (bill_directory / file_name).resolve()
    if bill_path.parent != bill_directory:
        return JSONResponse(
            status_code=404,
            content={"detail": "Bill not found"},
        )

    if not bill_path.is_file():
        order_id = int(file_name[len("order_"):-len("_bill.pdf")])
        generated_path = generate_bill_pdf(order_id, file_name)
        if not generated_path:
            return JSONResponse(
                status_code=404,
                content={"detail": "Bill not found"},
            )

        bill_path = Path(generated_path).resolve()
        if bill_path.parent != bill_directory or not bill_path.is_file():
            return JSONResponse(
                status_code=404,
                content={"detail": "Bill not found"},
            )

    return FileResponse(
        bill_path,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{file_name}"'},
    )


def save_to_db(order: dict):
    next_order_id = db_helper.get_next_order_id()

    # Insert individual items along with quantity in orders table
    for food_item, quantity in order.items():
        rcode = db_helper.insert_order_item(
            str(food_item),        # Ensure string
            int(quantity),         # Ensure integer
            int(next_order_id)     # Ensure integer
        )

        if rcode == -1:
            return -1

    # Now insert order tracking status
    db_helper.insert_order_tracking(next_order_id, "in progress")

    return next_order_id

def complete_order(parameters: dict, session_id: str, request: Request):
    if session_id not in inprogress_orders:
        fulfillment_text = "I'm having a trouble finding your order. Sorry! Can you place a new order please?"
        bill_url = None
    else:
        order = inprogress_orders[session_id]
        order_id = save_to_db(order)
        if order_id == -1:
            fulfillment_text = "Sorry, I couldn't process your order due to a backend error. " \
                               "Please place a new order again"
            bill_url = None
        else:
            order_total = db_helper.get_total_order_price(order_id)
            bill_name = f"order_{order_id}_bill.pdf"
            bill_path = generate_bill_pdf(order_id, bill_name)
            fulfillment_text = (
                f"Awesome. We have placed your order. Here is your order id # {order_id}. "
                f"Your order total is {order_total} which you can pay at the time of delivery!"
            )
            bill_url = None
            if bill_path:
                fulfillment_text += " Your bill has been generated."
                base_url = (
                    (settings.public_base_url or str(request.base_url)).rstrip("/")
                )
                bill_url = f"{base_url}/bills/{bill_name}"
            else:
                fulfillment_text += " I couldn't generate the bill; please contact the restaurant."
            
        del inprogress_orders[session_id]

    response = {"fulfillmentText": fulfillment_text}
    if bill_url:
        response["fulfillmentMessages"] = [
            {"text": {"text": [fulfillment_text]}},
            {
                "payload": {
                    "richContent": [[
                        {
                            "type": "button",
                            "text": "View or download your bill",
                            "link": bill_url,
                        }
                    ]]
                }
            },
        ]
    return JSONResponse(content=response)


def add_to_order(parameters: dict, session_id: str):
    food_items = _parameter_values(parameters, "food-item")
    quantities = _parameter_values(parameters, "number")

    if not food_items or not quantities or len(food_items) != len(quantities):
        fulfillment_text = "Please specify both the food item and quantity, for example: 2 Pav Bhaji."
    else:
        try:
            new_food_dict = {
                str(food_item): int(quantity)
                for food_item, quantity in zip(food_items, quantities)
            }
        except (TypeError, ValueError):
            return JSONResponse(content={
                "fulfillmentText": "Please specify a whole-number quantity for each food item."
            })

        if any(quantity <= 0 for quantity in new_food_dict.values()):
            return JSONResponse(content={
                "fulfillmentText": "Please specify a quantity greater than zero for each food item."
            })

        if session_id in inprogress_orders:
            current_food_dict = inprogress_orders[session_id]
            current_food_dict.update(new_food_dict)
            inprogress_orders[session_id] = current_food_dict
        else:
            inprogress_orders[session_id] = new_food_dict

        order_str = generic_helper.get_str_from_food_dict(inprogress_orders[session_id])
        fulfillment_text = f"So far you have: {order_str}. Do you need anything else?"

    return JSONResponse(content={
        "fulfillmentText": fulfillment_text
    })


def remove_from_order(parameters: dict, session_id: str):
    if session_id not in inprogress_orders:
        return JSONResponse(content={
            "fulfillmentText": "I'm having a trouble finding your order. Sorry! Can you place a new order please?"
        })
    
    food_items = _parameter_values(parameters, "food-item")
    if not food_items:
        return JSONResponse(content={
            "fulfillmentText": "Which food item would you like to remove?"
        })

    current_order = inprogress_orders[session_id]

    removed_items = []
    no_such_items = []

    for item in food_items:
        if item not in current_order:
            no_such_items.append(item)
        else:
            removed_items.append(item)
            del current_order[item]

    if len(removed_items) > 0:
        fulfillment_text = f'Removed {",".join(removed_items)} from your order!'

    if len(no_such_items) > 0:
        fulfillment_text = f' Your current order does not have {",".join(no_such_items)}'

    if len(current_order.keys()) == 0:
        fulfillment_text += " Your order is empty!"
    else:
        order_str = generic_helper.get_str_from_food_dict(current_order)
        fulfillment_text += f" Here is what is left in your order: {order_str}"

    return JSONResponse(content={
        "fulfillmentText": fulfillment_text
    })


def track_order(parameters: dict, session_id: str):
    try:
        order_id = int(parameters['number'][0])  # Assuming 'number' is a list
        order_status = db_helper.get_order_status(order_id)
        if order_status:
            fulfillment_text = f"The order status for order id: {order_id} is: {order_status}"
        else:
            fulfillment_text = f"No order found with order id: {order_id}"
    except Exception as e:
        fulfillment_text = f"An error occurred while tracking the order: {str(e)}"
    db_helper.update_order_status(order_id)
    return JSONResponse(content={
        "fulfillmentText": fulfillment_text
    })

