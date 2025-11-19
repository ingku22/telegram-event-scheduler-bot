from datetime import datetime
import random

HEADER = lambda text: f'{"-"*25}\n{text}\n{"-"*25}\n'

class EventScheduler: # Scheduling Agent, primary database for active and upcoming events
    def __init__(self):
        self.chat_id = None
        self.events = {}

    # def __get_collections(self):
    #     return # mongodb collection
    
    def set_chatID(self, chat_id):
        # put authentication here
        self.chat_id = chat_id

    def set_event(self, event):
        self.events[event.event_id] = event

    def get_auth(self):
        return [-1003436707750] #placeholder for approved chat_ids

    def get_events_list(self):
        eventList = list(self.events.values())
        return eventList
    
    def get_events_list_by_id(self, chat_id):
        return None
    
    def update_database(self):
        return None

    def discard_old_events(self):
        return

class Event:
    def __init__(self, chat_id, host, eventDetails):
        # For pin and editting purposes
        self.host = host
        self.chat_id = chat_id
        self.finished = False

        # For action purpose
        self.__generate_event_id()

        # get the contents based on eventDetails
        self.edit(eventDetails)
        
        self.attendees = []

    def set_message_id(self, message_id):
        self.message_id = message_id

    def date_is_valid(self, date):
        try:
            datetime.strptime(date, "%d/%m/%y %H%M")
            return True
        except:
            return False

    def __generate_event_id(self):
        self.event_id = random.randbytes(n=9).hex()

    def __check_finished(self):
        self.finished = datetime.today() > self.date

    def __str__(self):
        self.__check_finished()

        return f"""{self.event_name} (event_id: {self.event_id})
        Number of Attendees: {len(self.attendees)}
        Completed: {self.finished}"""

    def list_out(self, withTentatives=False):
        list_text = ""

        if withTentatives and len(self.attendees) > 0:
            return list_text

        elif len(self.attendees) > 0:
            for idx, attendee in enumerate(self.attendees):
                list_text += f"{idx+1}. {attendee.name}\n"
            
            return list_text
        
    def get_eventDetails(self):
        return {
            "Event Name": self.event_name,
            "Date": self.date.strftime('%d/%m/%y %H%M'),
            "Location": self.location,
            "Description": self.description
        }

    def notify(self): # define the content of the message to be sent to the groupchat
        attendees_list = self.list_out()
        event_details = HEADER(f"""{self.event_name}

Host: {self.host.name}
Date: {self.date.strftime("%d %B (%A)")}
Time: {self.date.strftime("%I:%M %p")}
Location: {self.location}""")

        message = event_details + f"\n{self.description}\n\nAttending:\n{attendees_list}\n"
        return message
    
    def edit(self, eventDetails):
        # Content of messages based on eventDetails
        if eventDetails['Event Name']:
            self.event_name = eventDetails["Event Name"]
        
        if eventDetails['Date']:
            self.date = eventDetails["Date"]

        if "Location" in eventDetails.keys():
            self.location = eventDetails["Location"]
        else:
            self.location = "(To be decided)"
        
        if "Description" in eventDetails.keys():
            self.description = eventDetails["Description"]
        else:
            self.description = "No Description"

    def attend(self, attendee):
        self.attendees.append(attendee)

    def withdraw(self, attendee_id):
        self.attendees = [attendee for attendee in self.attendees if attendee.id != attendee_id]

class Member:
    def __init__(self, User):
        self.id = User.id
        
        if User.username:
            self.name = f"@{User.username}"

        elif User.first_name and User.last_name:
            self.name = User.first_name + ' ' + User.last_name

        elif User.first_name:
            self.name = self.first_name






# newEvent = Event(host=Member(id=1643022346, name="Reimu"), 
#                  eventName="Dinner Buffet", 
#                  location="Gensokyo", 
#                  date="18/04/25 1900", # DD/MM/YY HH:MM
#                  description="Lots of food. I mean like a lot of food. So much that even Yuyuko can get full from it.") 

# newEvent.attend(Member(id=1643022346, name="Reimu"))
# newEvent.attend(Member(id=5023592395, name="Marisa"))
# newEvent.attend(Member(id=5835276142, name="Alice"))

# newEvent.withdraw(attendee_id=5835276142)

# message = newEvent.notify()
# print(message)

# print(newEvent.event_id)