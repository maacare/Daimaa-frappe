import re

def validate_mobile_no(number):
    # Return False if number is None or empty
    if not number:
        return False

    # Regular expression for a valid Indian mobile number
    pattern = r"^[6-9]{1}[0-9]{9}$"

    # Check if the number matches the pattern
    if re.match(pattern, str(number)):
        return True
    else:
        return False