import json
import re
import os

unsafe_packages_list = []
with open("packages.txt", "r") as file:
    for line in file:
        package_entry = line.strip()
        if package_entry:
            # Keep the full package@version for exact matching
            unsafe_packages_list.append(package_entry)

print(f"Loaded {len(unsafe_packages_list)} known unsafe packages")

def read_local_lockfile(filename):
    """
    Read package-lock.json or yarn.lock from local file
    """
    try:
        with open(filename, 'r', encoding='utf-8') as file:
            content = file.read()
        
        print(f"File size: {len(content):,} characters")
        
        # Check if it's a yarn.lock file based on filename or content
        # Be more specific: package-lock files should be treated as npm, not yarn
        if "package-lock" in filename.lower():
            # This is a package-lock.json file (npm format)
            return {"type": "npm", "content": json.loads(content)}
        elif "yarn.lock" in filename.lower() or ("lockfile.txt" in filename.lower() and "# yarn lockfile" in content):
            return {"type": "yarn", "content": content}
        else:
            # Try to detect based on content
            if "# yarn lockfile" in content or content.strip().startswith('"') and '@' in content and ':\n' in content:
                return {"type": "yarn", "content": content}
            else:
                # Assume it's package-lock.json
                return {"type": "npm", "content": json.loads(content)}
            
    except FileNotFoundError:
        print(f"Error: File '{filename}' not found")
        return None
    except json.JSONDecodeError as e:
        print(f"Error parsing JSON: {e}")
        return None
    except Exception as e:
        print(f"Error reading file: {e}")
        return None

def extract_packages_from_lock(lock_data):
    """
    Extract package names from package-lock.json or yarn.lock
    """
    packages_found = set()
    
    if lock_data["type"] == "yarn":
        # Parse yarn.lock format to extract package@version
        content = lock_data["content"]
        
        for line in content.split('\n'):
            line = line.strip()
            if line and not line.startswith('#') and '@' in line and line.endswith(':'):
                # Remove quotes and colon from the line
                cleaned_line = line.strip('"').rstrip(':')
                
                # Handle different package@version formats
                if cleaned_line.startswith('@') and cleaned_line.count('@') > 1:
                    # Scoped package like "@scope/package@1.0.0"
                    # Find the last @ which separates package name from version
                    last_at = cleaned_line.rfind('@')
                    package_name = cleaned_line[:last_at]
                    version = cleaned_line[last_at+1:]
                    # For scoped packages, we need to check if version contains ranges
                    if '^' in version or '~' in version or '>' in version or '<' in version:
                        # Skip version ranges, we only want exact versions
                        continue
                    packages_found.add(f"{package_name}@{version}")
                elif '@' in cleaned_line and not cleaned_line.startswith('@'):
                    # Normal package like "zen-observable@0.8.15"
                    parts = cleaned_line.split('@')
                    if len(parts) == 2:
                        package_name = parts[0]
                        version = parts[1]
                        # Skip version ranges
                        if '^' in version or '~' in version or '>' in version or '<' in version:
                            continue
                        packages_found.add(f"{package_name}@{version}")
        
        # Also extract exact versions from version lines
        lines = content.split('\n')
        current_package = None
        for line in lines:
            line = line.strip()
            if line.endswith(':') and '@' in line and not line.startswith('#'):
                # This is a package line, extract the base package name
                cleaned_line = line.strip('"').rstrip(':')
                if cleaned_line.startswith('@') and cleaned_line.count('@') > 1:
                    last_at = cleaned_line.rfind('@')
                    current_package = cleaned_line[:last_at]
                elif '@' in cleaned_line and not cleaned_line.startswith('@'):
                    current_package = cleaned_line.split('@')[0]
            elif line.startswith('version ') and current_package:
                # Extract the exact version
                version_match = re.search(r'version "([^"]+)"', line)
                if version_match:
                    exact_version = version_match.group(1)
                    packages_found.add(f"{current_package}@{exact_version}")
    
    elif lock_data["type"] == "npm":
        # Parse package-lock.json format
        package_lock_data = lock_data["content"]
        
        # Extract package@version from dependencies
        if "dependencies" in package_lock_data:
            for package_name, package_info in package_lock_data["dependencies"].items():
                if isinstance(package_info, dict) and "version" in package_info:
                    version = package_info["version"]
                    packages_found.add(f"{package_name}@{version}")
                else:
                    # Fallback: just package name if no version info
                    packages_found.add(package_name)
        
        # Extract package@version from packages (npm v2+ format)
        if "packages" in package_lock_data:
            for package_path, package_info in package_lock_data["packages"].items():
                if package_path and package_path != "":
                    # Remove node_modules/ prefix if present
                    package_name = package_path.replace("node_modules/", "")
                    if package_name and isinstance(package_info, dict) and "version" in package_info:
                        version = package_info["version"]
                        packages_found.add(f"{package_name}@{version}")
    
    return packages_found

def scan_packages_against_unsafe_list(lock_packages, unsafe_packages_known):
    """
    Compare packages from lock file against unsafe packages list
    """
    unsafe_set = set(unsafe_packages_known)
    lock_set = set(lock_packages)
    
    unsafe_packages_found = lock_set & unsafe_set  # Packages that are in both lists (unsafe)
    safe_packages = lock_set - unsafe_set  # Packages that are NOT in the unsafe list
    
    return {
        'total_packages': len(lock_set),
        'safe_packages': list(safe_packages),
        'unsafe_packages': list(unsafe_packages_found),
        'safe_count': len(safe_packages),
        'unsafe_count': len(unsafe_packages_found)
    }

# Main scanning function
def scan_local_lockfile(filename):
    """
    Main function to scan a local lockfile against safe packages
    """
    print(f"Scanning local lockfile: {filename}")
    
    # Read the local lockfile
    lock_data = read_local_lockfile(filename)
    if not lock_data:
        return
    
    # Extract packages
    lock_packages = extract_packages_from_lock(lock_data)
    print(f"Found {len(lock_packages)} packages in lock file")
    
    # Scan against unsafe list
    results = scan_packages_against_unsafe_list(lock_packages, unsafe_packages_list)
    
    # Display results
    print(f"\n--- Scan Results ---")
    print(f"Total packages: {results['total_packages']}")
    print(f"Safe packages: {results['safe_count']}")
    print(f"Unsafe packages: {results['unsafe_count']}")
    
    if results['unsafe_packages']:
        print(f"\n--- Unsafe Packages Found in This File ---")
        for pkg in sorted(results['unsafe_packages']):
            print(f"  ⚠️  {pkg}")
    else:
        print(f"\n✅ No unsafe packages found! All packages are safe.")
    
    return results


# Scan all files in the lockfiles directory
def scan_lockfiles_directory(directory_path):
    """
    Scan all files in the lockfiles directory
    """
    if not os.path.exists(directory_path):
        print(f"Error: Directory '{directory_path}' not found")
        return
    
    if not os.path.isdir(directory_path):
        print(f"Error: '{directory_path}' is not a directory")
        return
    
    # Get all files in the directory
    files = [f for f in os.listdir(directory_path) if os.path.isfile(os.path.join(directory_path, f))]
    
    if not files:
        print(f"No files found in directory '{directory_path}'")
        return
    
    print(f"Found {len(files)} files in '{directory_path}' directory")
    print(f"Files: {', '.join(files)}")
    print("=" * 80)
    
    all_results = {}
    total_unsafe_packages = set()
    total_packages_scanned = 0
    
    # Scan each file
    for filename in files:
        filepath = os.path.join(directory_path, filename)
        print(f"\n{'='*20} Scanning: {filename} {'='*20}")
        
        results = scan_local_lockfile(filepath)
        if results:
            all_results[filename] = results
            total_unsafe_packages.update(results['unsafe_packages'])
            total_packages_scanned += results['total_packages']
    
    # Summary report
    print(f"\n{'='*80}")
    print(f"SUMMARY REPORT - Scanned {len(files)} lockfiles")
    print(f"{'='*80}")
    print(f"Total packages scanned across all files: {total_packages_scanned}")
    print(f"Unique unsafe packages found: {len(total_unsafe_packages)}")
    
    if total_unsafe_packages:
        print(f"\n--- ALL UNSAFE PACKAGES FOUND ---")
        for pkg in sorted(total_unsafe_packages):
            print(f"  ⚠️  {pkg}")
            # Show which files contain this unsafe package
            containing_files = [f for f, results in all_results.items() if pkg in results['unsafe_packages']]
            print(f"      Found in: {', '.join(containing_files)}")
    else:
        print(f"\n✅ No unsafe packages found in any lockfile! All packages are safe.")
    
    # File-by-file summary
    print(f"\n--- PER-FILE SUMMARY ---")
    for filename, results in all_results.items():
        status = "❌ UNSAFE" if results['unsafe_count'] > 0 else "✅ SAFE"
        print(f"{filename}: {results['total_packages']} packages, {results['unsafe_count']} unsafe {status}")


# Scan all files in the lockfiles directory
lockfiles_directory = "lockfiles"
scan_lockfiles_directory(lockfiles_directory)
