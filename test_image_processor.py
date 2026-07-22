from services.image_processor import validate_image

with open("Pofile.png", "rb") as f:
    success, result = validate_image(f)

print("Success:", success)

if success:
    print("Image validated successfully!")
    print("Format:", result.format)
    print("Size:", result.size)
else:
    print("Error:", result)