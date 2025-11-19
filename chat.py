import logging
from eventHandler import EventScheduler, Event, Member

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, ReplyKeyboardRemove, Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    CallbackQueryHandler,
    MessageHandler,
    filters,
)

# Enable logging
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
# set higher logging level for httpx to avoid all GET and POST requests being logged
logging.getLogger("httpx").setLevel(logging.WARNING)

logger = logging.getLogger(__name__)

CHOOSING, TYPING_REPLY = range(2)

FORM_QUESTIONS = {"Event Name": "What is the name of the event?",
                  "Date": "When is the event starting? (provide response in DD/MM/YY [24-hour HHMM])",
                  "Location": "Where will the event take place?",
                  "Description": "Provide a brief description of the event, along with any additional details."}

EVENTSCHEDULER = EventScheduler()
SESSIONS = {}

# Keyboards
reply_keyboard = [
    ["Event Name"],
    ["Date", "Location"],
    ["Description"],
    ["Done"],
]

eventAction_keyboard = lambda event: InlineKeyboardMarkup([
    [InlineKeyboardButton("JOIN/LEAVE", callback_data=f"{event.event_id}_TOGGLEJOIN")],
    [InlineKeyboardButton("REQUEST", callback_data=f"{event.event_id}_REQUEST")]
])

markup = ReplyKeyboardMarkup(reply_keyboard, one_time_keyboard=True)

# Function Tools ----------------------------------------------------------------
def facts_to_str(user_data: dict[str, str]) -> str:
    """Helper function for formatting the gathered user info."""
  
    facts = [f"{key} - {value}" if key not in ['delete', 'edit'] else '' for key, value in user_data.items()]
    return "\n".join(facts).join(["\n", "\n"])

async def clear(update: Update, context) -> None:
    """Sends a message to remove the custom keyboard."""
    await update.message.reply_text(
        "Removing keyboard...",
        reply_markup=ReplyKeyboardRemove()
    )


# Conversation Functions ----------------------------------------------------------------

# async def simulEventPost(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
#     """Notifies the chat that the user has created a new event, then followed by the event details message."""

#     await update.message.reply_text("⚠️ __WARNING: This is a simulation. Do NOT Press any buttons unless specified by the developer while this bot is in production stage.__ ⚠️")


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """get chat id, authenticate that this is an authorized group chat, create a new session"""
    chat_id = update.effective_chat.id
    logger.info(chat_id)
    
    if chat_id < 0: # groupchat and EventScheduler.get_auth
        # set eventscheduler agent as a session
        # SESSIONS[chat_id] = EventScheduler()
        await update.message.reply_text("Event Scheduler Bot has been set up on this chat.")
    else:
        await update.message.reply_text("Please add this bot to an Authorized groupchat.")


async def eventInfo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    eventsList = EVENTSCHEDULER.get_events_list()
    if len(eventsList) > 0:
        message = ""
        for events in eventsList:
            message += events + "\n\n"
            await update.message.reply_text(message)

    else:
        await update.message.reply_text("There are currently no events.")


async def eventCreate(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Start the conversation to make new event and ask user for event details."""
    context.user_data["delete"] = [] # track messages to delete

    # get the information of the user to init the event (member_id)
    user_id = update.effective_user.id
    username = update.effective_user.username
    
    logger.info(f"User Details: {username} (ID {user_id})")

    del_message = await update.message.reply_text(
        "Hi! I am Event Scheduler Bot. I will be handling the Events you are hosting. "
        "Why don't you tell me some details about the event?",
        reply_markup=markup,
    )

    context.user_data["delete"].append(del_message.message_id)

    return CHOOSING


async def regular_choice(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Ask the user for info about the selected predefined choice."""
    text = update.message.text
    context.user_data["choice"] = text
    question = await update.message.reply_text(f"{FORM_QUESTIONS[text]}")

    context.user_data["delete"] += [update.message.message_id, question.message_id]

    return TYPING_REPLY


async def received_information(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Store info provided by user and ask for the next category."""
    user_data = context.user_data
    text = update.message.text
    category = user_data["choice"]

    # put validation here
    if category == "Date" and not Event.date_is_valid(text):
        error_message = await update.message.reply_text(
            "Invalid Date input. Please input a Date in the DD/MM/YY HHMM format. "
            "(i.e. 10 December 2025 2pm -> 10/12/25 1400)"
            )
        
        context.user_data["delete"] += [update.message.message_id, error_message.message_id]

        return TYPING_REPLY

    user_data[category] = text
    del user_data["choice"]

    confirmation = await update.message.reply_text(
        "Nice! Here are the Event Details so far."
        f"{facts_to_str(user_data)}You can tell me more, or change your opinion"
        " on something.",
        reply_markup=markup,
    )

    context.user_data["delete"] += [update.message.message_id, confirmation.message_id]

    return CHOOSING


async def postEvent(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Display the gathered info and end the conversation."""
    user_data = context.user_data
    chat_id = update.effective_chat.id

    # ensure relevant columns in user_data exist
    necessary_fields = set(['Event Name', 'Date'])
    if not necessary_fields.issubset(user_data):
        error_message = await context.bot.sendMessage(
            chat_id=chat_id,
            text="To create an event, you must minimally have an Event Name and valid Date."
        )

        user_data['delete'] += [update.message.message_id, error_message.message_id]
        return CHOOSING

    # delete all previous event creation messages and irrelevant columns in user_data
    user_data['delete'].append(update.message.message_id)

    await context.bot.delete_messages(
        chat_id=chat_id,
        message_ids=user_data['delete']
    )

    if "delete" in user_data:
        del user_data["delete"]
    if "choice" in user_data:
        del user_data["choice"]

    # --- Edit section ---
    if "edit" in user_data:
        targetEvent = user_data["edit"]
        del user_data["edit"]
        targetEvent.edit(user_data)
        user_data.clear()

        # Update the event notification
        markup = eventAction_keyboard(event=targetEvent)
        newEventMessage = targetEvent.notify()
        await context.bot.edit_message_text(
                chat_id=chat_id,
                message_id= targetEvent.message_id,
                text= newEventMessage,
                reply_markup=markup
            )
        
        # notify everyone that event has changes
        await context.bot.sendMessage( 
            chat_id=chat_id,
            text=f"{targetEvent.host.name} has updated {targetEvent.event_name}! (ID: {targetEvent.event_id})",
            reply_markup=None,
            reply_to_message_id=targetEvent.message_id
        )

        return ConversationHandler.END

    # --- Create Section ---
    # create Host and Event
    host = Member(update.effective_user)
    new_event = Event(
        host=host,
        chat_id=chat_id,
        eventDetails=user_data
        )
    
    # Notify the user that the event has been created
    await context.bot.sendMessage(
        chat_id=chat_id,
        text=f"{host.name} has created a new event! (ID: {new_event.event_id})",
        reply_markup=None
    )

    user_data.clear()

    # Notify everyone on the new event
    EventMessage = new_event.notify()
    reply_markup = eventAction_keyboard(new_event)

    notification = await context.bot.sendMessage(
        chat_id=chat_id,
        text=EventMessage,
        reply_markup=reply_markup
    )

    new_event.set_message_id(notification.message_id)
    if EVENTSCHEDULER:
        EVENTSCHEDULER.set_event(new_event) # add event to global variable

    
    return ConversationHandler.END


async def eventAction_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handles the event actions done to the events class (EDIT/WITHDRAW)"""
    # answer the query
    query = update.callback_query
    await query.answer()
    
    # parse the query and get the relevant materials for action
    targetEventID, eventAction = query.data.split('_')
    
    targetEvent = EVENTSCHEDULER.events[targetEventID]
    markup = eventAction_keyboard(event=targetEvent)

    user_id = update.effective_user.id
    username = update.effective_user.username # default user's name
    chat_id = update.effective_chat.id

    if eventAction == "TOGGLEJOIN": # handle join/leave action
        
        # handle getting member's name or some shit
        thisMember = Member(update.effective_user)

        # add or remove the member from the event depending if they are inside
        eventAttendeesID = [attendee.id for attendee in targetEvent.attendees]

        if user_id not in eventAttendeesID:
            targetEvent.attend(thisMember)
            await context.bot.sendMessage(chat_id=chat_id,
                                          text=f'{thisMember.name} has joined "{targetEvent.event_name}"')
        else:
            targetEvent.withdraw(attendee_id=user_id)
            await context.bot.sendMessage(chat_id=chat_id,
                                          text=f'{thisMember.name} has left "{targetEvent.event_name}"')

        newEventMessage = targetEvent.notify()

        await context.bot.edit_message_text(
                chat_id=chat_id,
                message_id= targetEvent.message_id,
                text= newEventMessage,
                reply_markup=markup
            )
        
    elif eventAction == "REQUEST":
        # get the attendees id list to check if they are in the event
        eventAttendeesID = [attendee.id for attendee in targetEvent.attendees]
        
        if user_id in eventAttendeesID:
            await context.bot.sendMessage(chat_id=chat_id,
                                    text=f'@{username} has made a request to "{targetEvent.event_name}"')
            
        else:
            await context.bot.sendMessage(chat_id=chat_id,
                                    text=f'⛔ @{username} Your request has been denied. Join the event to submit a request. ⛔')


async def eventEdit(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Edits the event by event_id, authorize that only the host can edit"""
    event_id = context.args[0]
    eventTable = EVENTSCHEDULER.events
    user_id = update.effective_user.id
    chat_id = update.effective_chat.id
    user_data = context.user_data

    if event_id in eventTable.keys(): # if event exist
        event = eventTable[event_id]

        if event.host.id == user_id: # only host can edit
            eventDetails = event.get_eventDetails()
            for category, value in eventDetails.items():
                user_data[category] = value

            del_message = await update.message.reply_text(
                f"Hi! I am Event Scheduler Bot. I will be helping you edit {event.event_name}! "
                "What would you like to edit in this event?",
                reply_markup=markup,
            )

            user_data['delete'] = [del_message.message_id]
            user_data['edit'] = event

            return CHOOSING

        else:
            await context.bot.sendMessage(
                chat_id=chat_id,
                text=f'⛔ You are not authorized to edit this event. ⛔')
            
            return ConversationHandler.END
            
    else:
        await context.bot.sendMessage(
            chat_id=chat_id,
            text=f'Event (ID: {event_id}) does not exist.')
        
        return ConversationHandler.END


async def eventDelete(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Delete the event by event_id, authorize that only the host can delete"""
    event_id = context.args[0]
    eventTable = EVENTSCHEDULER.events
    user_id = update.effective_user.id
    chat_id = update.effective_chat.id

    if event_id in eventTable.keys(): # check for existing event
        event = eventTable[event_id]

        if event.host.id == user_id: # check for user authorization
            del eventTable[event_id]
            await context.bot.sendMessage(
                chat_id=chat_id,
                text=f'Event (ID: {event_id}) has been deleted.')
        
        else:
            await context.bot.sendMessage(
                chat_id=chat_id,
                text=f'⛔ You are not authorized to delete this event. ⛔')
    else:
        await context.bot.sendMessage(
                chat_id=chat_id,
                text=f'Event (ID: {event_id}) does not exist.')

def main() -> None:
    """Run the bot."""
    # Create the Application and pass it your bot's token.
    application = Application.builder().token("8433500381:AAHNkFQHizOpNvGDZjf-jLE63EHeMkGWPVc").build()

    # Add command handlers
    application.add_handler(CommandHandler("start", start)) # check authorization, create new session, 
    application.add_handler(CommandHandler("clear", clear))
    application.add_handler(CommandHandler("list", eventInfo)) # calls eventScheduler information
    application.add_handler(CommandHandler("delete", eventDelete)) # delete the event 
    # application.add_handler(CommandHandler("simulation", simulEventPost))
    application.add_handler(CallbackQueryHandler(eventAction_handler))

    # Add conversation handler with the states CHOOSING, TYPING_CHOICE and TYPING_REPLY
    conv_handler = ConversationHandler(
        entry_points=[CommandHandler("event", eventCreate), CommandHandler("edit", eventEdit)],
        states={
            CHOOSING: [
                MessageHandler(
                    filters.Regex(f"^({'|'.join(list(FORM_QUESTIONS.keys()))})$"), regular_choice
                ),
            ],

            TYPING_REPLY: [
                MessageHandler(
                    filters.TEXT & ~(filters.COMMAND | filters.Regex("^Done$")),
                    received_information,
                )
            ],
        },
        fallbacks=[MessageHandler(filters.Regex("^Done$"), postEvent)],
    )

    application.add_handler(conv_handler)

    # Run the bot until the user presses Ctrl-C
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()