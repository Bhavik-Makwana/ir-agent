import os

SKILLS_DIR = "skills"

def _parse_frontmatter(content: str):
    """Simple parser for YAML frontmatter in Markdown files."""
    if not content.startswith("---"):
        return {}, content
    
    parts = content.split("---", 2)
    if len(parts) < 3:
        return {}, content
        
    frontmatter_text = parts[1].strip()
    markdown_content = parts[2].strip()
    
    metadata = {}
    for line in frontmatter_text.split("\n"):
        if ":" in line:
            key, value = line.split(":", 1)
            metadata[key.strip()] = value.strip()
            
    return metadata, markdown_content

def get_available_skills() -> str:
    """Scans the skills directory and returns a formatted string of available skills."""
    if not os.path.exists(SKILLS_DIR):
        return ""
        
    skills_text = "<available_skills>\n"
    found_skills = False
    
    for filename in os.listdir(SKILLS_DIR):
        if filename.endswith(".md"):
            filepath = os.path.join(SKILLS_DIR, filename)
            try:
                with open(filepath, "r") as f:
                    content = f.read()
                    metadata, _ = _parse_frontmatter(content)
                    
                    name = metadata.get("name")
                    description = metadata.get("description")
                    
                    if name and description:
                        skills_text += f"- {name}: {description}\n"
                        found_skills = True
            except Exception as e:
                print(f"Error reading skill file {filename}: {e}")
                
    skills_text += "</available_skills>"
    
    return skills_text if found_skills else ""

def get_skill(name: str) -> str:
    """Reads a specific skill file and returns its content wrapped in activated tags."""
    if not os.path.exists(SKILLS_DIR):
        return f"Error: Skills directory '{SKILLS_DIR}' not found."
        
    for filename in os.listdir(SKILLS_DIR):
        if filename.endswith(".md"):
            filepath = os.path.join(SKILLS_DIR, filename)
            try:
                with open(filepath, "r") as f:
                    content = f.read()
                    metadata, markdown_content = _parse_frontmatter(content)
                    
                    if metadata.get("name") == name:
                        return f"<activated_skill name=\"{name}\">\n<instructions>\n{markdown_content}\n</instructions>\n</activated_skill>"
            except Exception as e:
                return f"Error reading skill file {filename}: {e}"
                
    return f"Skill '{name}' not found."
